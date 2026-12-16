//! Stripe for the SARE Marketplace (docs/MARKETPLACE.md, step M3).
//!
//! Only the parts that need no network: checking the signature on a webhook,
//! reading the events SARE cares about, the form for a Checkout Session and
//! the creator's share of a sale. The directory calls Stripe's API with these.
//! Keys never live in the repository: `STRIPE_WEBHOOK_SECRET` and
//! `STRIPE_SECRET_KEY` are secrets on the server.
use crate::market::Currency;
use serde::Deserialize;

/// Oldest webhook signature accepted, in seconds (Stripe's own default).
pub const TOLERANCE: u64 = 300;

/// Stripe's lowercase currency code.
pub fn currency_code(currency: Currency) -> &'static str {
    match currency {
        Currency::Nok => "nok",
        Currency::Eur => "eur",
        Currency::Usd => "usd",
    }
}

/// Check a `Stripe-Signature` header (`t=<unix>,v1=<hex>,...`) against the
/// raw request body and the endpoint's signing secret (`whsec_...`).
pub fn verify_signature(
    payload: &[u8],
    header: &str,
    secret: &str,
    now: u64,
) -> Result<(), String> {
    let mut time = None;
    let mut signatures = Vec::new();
    for part in header.split(',') {
        match part.trim().split_once('=') {
            Some(("t", t)) => time = t.parse::<u64>().ok(),
            Some(("v1", sig)) => signatures.push(sig),
            _ => {}
        }
    }
    let time = time.ok_or("Missing timestamp in Stripe-Signature")?;
    if signatures.is_empty() {
        return Err("No v1 signature in Stripe-Signature".into());
    }
    if now.abs_diff(time) > TOLERANCE {
        return Err("Stripe signature is too old".into());
    }
    let mut signed = Vec::with_capacity(payload.len() + 12);
    signed.extend_from_slice(time.to_string().as_bytes());
    signed.push(b'.');
    signed.extend_from_slice(payload);
    let expected = crate::identity::hex(&crate::s3::hmac(secret.as_bytes(), &signed));
    if signatures
        .iter()
        .any(|sig| same(sig.as_bytes(), expected.as_bytes()))
    {
        Ok(())
    } else {
        Err("Stripe signature does not match".into())
    }
}

/// Constant-time comparison, so a wrong signature takes as long as a near one.
fn same(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

/// What a webhook event means for the marketplace.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Event {
    /// A Checkout Session was paid: grant `product` to `owner`.
    Paid {
        session: String,
        /// The PaymentIntent, used as the order reference everywhere else.
        order: String,
        owner: String,
        product: String,
        currency: String,
        /// Before discounts and tax; it includes VAT where prices are
        /// shown with VAT (NOK, EUR).
        subtotal: i64,
        total: i64,
        /// VAT Stripe Tax collected (`total_details.amount_tax`).
        tax: i64,
    },
    /// The whole payment was refunded: revoke the purchase.
    Refunded { order: String },
    /// The buyer opened a chargeback: revoke the purchase.
    Disputed { order: String },
    /// Any other event (a partial refund, an unpaid session, ...): ignore.
    Ignored(String),
}

#[derive(Deserialize)]
struct Envelope {
    #[serde(rename = "type")]
    kind: String,
    data: Data,
}
#[derive(Deserialize)]
struct Data {
    object: serde_json::Value,
}

/// Read a verified webhook body.
pub fn parse_event(payload: &[u8]) -> Result<Event, String> {
    let envelope: Envelope =
        serde_json::from_slice(payload).map_err(|_| "Not a Stripe event".to_string())?;
    let object = &envelope.data.object;
    let text = |key: &str| object.get(key).and_then(|v| v.as_str()).map(str::to_owned);
    let meta = |key: &str| {
        object
            .get("metadata")
            .and_then(|m| m.get(key))
            .and_then(|v| v.as_str())
            .map(str::to_owned)
    };
    let missing = |what: &str| format!("{} has no {what}", envelope.kind);
    Ok(match envelope.kind.as_str() {
        "checkout.session.completed" | "checkout.session.async_payment_succeeded" => {
            if text("payment_status").as_deref() != Some("paid") {
                return Ok(Event::Ignored(envelope.kind));
            }
            Event::Paid {
                session: text("id").ok_or_else(|| missing("id"))?,
                order: text("payment_intent").ok_or_else(|| missing("payment_intent"))?,
                owner: meta("owner").ok_or_else(|| missing("owner"))?,
                product: meta("product").ok_or_else(|| missing("product"))?,
                currency: text("currency").ok_or_else(|| missing("currency"))?,
                subtotal: object
                    .get("amount_subtotal")
                    .and_then(|v| v.as_i64())
                    .ok_or_else(|| missing("amount_subtotal"))?,
                total: object
                    .get("amount_total")
                    .and_then(|v| v.as_i64())
                    .ok_or_else(|| missing("amount_total"))?,
                tax: object
                    .get("total_details")
                    .and_then(|t| t.get("amount_tax"))
                    .and_then(|v| v.as_i64())
                    .unwrap_or(0),
            }
        }
        "charge.refunded" => {
            if object.get("refunded").and_then(|v| v.as_bool()) != Some(true) {
                return Ok(Event::Ignored("charge.refunded (partial)".into()));
            }
            Event::Refunded {
                order: text("payment_intent").ok_or_else(|| missing("payment_intent"))?,
            }
        }
        "charge.dispute.created" => Event::Disputed {
            order: text("payment_intent").ok_or_else(|| missing("payment_intent"))?,
        },
        _ => Event::Ignored(envelope.kind),
    })
}

/// One product a buyer is about to pay for.
#[derive(Clone, Debug)]
pub struct Checkout<'a> {
    pub product: &'a str,
    /// Shown on the Checkout page and the receipt.
    pub name: &'a str,
    /// The buyer's SARE ID owner tag.
    pub owner: &'a str,
    pub currency: Currency,
    /// Minor units. NOK and EUR prices include VAT; USD prices get US sales
    /// tax on top, as US buyers expect.
    pub amount: u32,
    pub success_url: &'a str,
    pub cancel_url: &'a str,
}

/// Stripe's tax code for "General - Electronically Supplied Services".
pub const TAX_CODE: &str = "txcd_10000000";

impl Checkout<'_> {
    /// The form for `POST /v1/checkout/sessions` on SARE's platform account.
    /// The owner and product go on both the session and the PaymentIntent,
    /// so refunds and chargebacks can be matched to the purchase later.
    pub fn form(&self) -> Vec<(String, String)> {
        let inclusive = !matches!(self.currency, Currency::Usd);
        let mut form: Vec<(String, String)> = [
            ("mode", "payment"),
            ("success_url", self.success_url),
            ("cancel_url", self.cancel_url),
            ("client_reference_id", self.owner),
            ("automatic_tax[enabled]", "true"),
            ("line_items[0][quantity]", "1"),
            (
                "line_items[0][price_data][currency]",
                currency_code(self.currency),
            ),
            ("line_items[0][price_data][product_data][name]", self.name),
            (
                "line_items[0][price_data][product_data][tax_code]",
                TAX_CODE,
            ),
            (
                "line_items[0][price_data][tax_behavior]",
                if inclusive { "inclusive" } else { "exclusive" },
            ),
            ("metadata[owner]", self.owner),
            ("metadata[product]", self.product),
            ("payment_intent_data[metadata][owner]", self.owner),
            ("payment_intent_data[metadata][product]", self.product),
        ]
        .into_iter()
        .map(|(k, v)| (k.to_owned(), v.to_owned()))
        .collect();
        form.push((
            "line_items[0][price_data][unit_amount]".into(),
            self.amount.to_string(),
        ));
        form
    }
}

/// Form-encode `pairs` for a Stripe API request body.
pub fn encode_form(pairs: &[(String, String)]) -> String {
    let encode = |text: &str| {
        let mut out = String::with_capacity(text.len());
        for byte in text.bytes() {
            match byte {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                    out.push(byte as char)
                }
                _ => out.push_str(&format!("%{byte:02X}")),
            }
        }
        out
    };
    pairs
        .iter()
        .map(|(k, v)| format!("{}={}", encode(k), encode(v)))
        .collect::<Vec<_>>()
        .join("&")
}

/// The creator's share of a sale in minor units: `net` (what the buyer
/// paid less VAT, `total - tax`), less SARE's cut (`cut_percent`, rounded to the nearest minor unit) and
/// Stripe's fee for the payment. Never below zero.
pub fn creator_share(net: i64, cut_percent: u32, stripe_fee: i64) -> i64 {
    let cut = (net * i64::from(cut_percent) + 50) / 100;
    (net - cut - stripe_fee).max(0)
}

/// The body for `POST /v2/core/accounts`: a creator who receives SARE's
/// transfers (recipient configuration) and sees them in the Express
/// Dashboard. SARE, the merchant of record, pays Stripe's fees and carries
/// losses, as Stripe requires for this setup.
pub fn recipient_account(email: &str, country: &str) -> serde_json::Value {
    serde_json::json!({
        "contact_email": email,
        "identity": { "country": country },
        "dashboard": "express",
        "defaults": {
            "responsibilities": {
                "fees_collector": "application",
                "losses_collector": "application"
            }
        },
        "configuration": {
            "recipient": {
                "capabilities": {
                    "stripe_balance": { "stripe_transfers": { "requested": true } }
                }
            }
        },
        "include": ["configuration.recipient", "identity", "defaults"]
    })
}
/// The body for `POST /v2/core/account_links`: Stripe-hosted onboarding
/// for the recipient configuration. Stripe sends the creator to
/// `return_url` when they finish or leave, and also when the link expired.
pub fn onboarding_link(account: &str, return_url: &str) -> serde_json::Value {
    serde_json::json!({
        "account": account,
        "use_case": {
            "type": "account_onboarding",
            "account_onboarding": {
                "configurations": ["recipient"],
                "return_url": return_url,
                "refresh_url": return_url
            }
        }
    })
}

/// The form for `POST /v1/transfers` that pays a creator `amount` for
/// `order`, tied to the buyer's charge so it waits for that money to be
/// available instead of needing SARE's own balance.
pub fn transfer_form(
    amount: i64,
    currency: &str,
    destination: &str,
    charge: &str,
    order: &str,
    product: &str,
) -> Vec<(String, String)> {
    [
        ("amount", amount.to_string()),
        ("currency", currency.to_owned()),
        ("destination", destination.to_owned()),
        ("source_transaction", charge.to_owned()),
        ("transfer_group", order.to_owned()),
        ("description", format!("SARE Marketplace sale of {product}")),
        ("metadata[order]", order.to_owned()),
        ("metadata[product]", product.to_owned()),
    ]
    .into_iter()
    .map(|(k, v)| (k.to_owned(), v))
    .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn header(payload: &[u8], secret: &str, time: u64) -> String {
        let mut signed = time.to_string().into_bytes();
        signed.push(b'.');
        signed.extend_from_slice(payload);
        let sig = crate::identity::hex(&crate::s3::hmac(secret.as_bytes(), &signed));
        format!("t={time},v1={sig},v0=ignored")
    }

    #[test]
    fn webhook_signatures_are_checked() {
        let body = br#"{"type":"ping"}"#;
        let secret = "whsec_test";
        let now = 1_800_000_000;
        let good = header(body, secret, now);
        assert_eq!(verify_signature(body, &good, secret, now + 10), Ok(()));
        // A second (rolled) secret's signature in the same header still passes.
        let old = header(body, "whsec_old", now);
        let new_sig = good.split(',').nth(1).unwrap();
        assert_eq!(
            verify_signature(body, &format!("{old},{new_sig}"), secret, now),
            Ok(())
        );
        assert!(verify_signature(b"{\"type\":\"pong\"}", &good, secret, now).is_err());
        assert!(verify_signature(body, &good, "whsec_other", now).is_err());
        assert!(verify_signature(body, &good, secret, now + TOLERANCE + 1).is_err());
        assert!(verify_signature(body, "v1=abc", secret, now).is_err());
        assert!(verify_signature(body, &format!("t={now}"), secret, now).is_err());
    }

    #[test]
    fn paid_sessions_refunds_and_disputes_are_read() {
        let paid = br#"{"id":"evt_1","type":"checkout.session.completed","data":{"object":{
            "id":"cs_test_1","payment_status":"paid","payment_intent":"pi_1","currency":"nok",
            "amount_subtotal":4900,"amount_total":4900,"total_details":{"amount_tax":980},
            "metadata":{"owner":"0123456789abcdef0123456789abcdef","product":"cool-car"}}}}"#;
        assert_eq!(
            parse_event(paid),
            Ok(Event::Paid {
                session: "cs_test_1".into(),
                order: "pi_1".into(),
                owner: "0123456789abcdef0123456789abcdef".into(),
                product: "cool-car".into(),
                currency: "nok".into(),
                subtotal: 4900,
                total: 4900,
                tax: 980,
            })
        );
        let unpaid = br#"{"type":"checkout.session.completed","data":{"object":{"payment_status":"unpaid"}}}"#;
        assert!(matches!(parse_event(unpaid), Ok(Event::Ignored(_))));
        let no_owner = br#"{"type":"checkout.session.completed","data":{"object":{
            "id":"cs","payment_status":"paid","payment_intent":"pi","currency":"nok",
            "amount_subtotal":1,"amount_total":1,"metadata":{"product":"x"}}}}"#;
        assert!(parse_event(no_owner).is_err());

        let refunded = br#"{"type":"charge.refunded","data":{"object":{"refunded":true,"payment_intent":"pi_1"}}}"#;
        assert_eq!(
            parse_event(refunded),
            Ok(Event::Refunded {
                order: "pi_1".into()
            })
        );
        let partial = br#"{"type":"charge.refunded","data":{"object":{"refunded":false,"payment_intent":"pi_1"}}}"#;
        assert!(matches!(parse_event(partial), Ok(Event::Ignored(_))));
        let dispute = br#"{"type":"charge.dispute.created","data":{"object":{"charge":"ch_1","payment_intent":"pi_1"}}}"#;
        assert_eq!(
            parse_event(dispute),
            Ok(Event::Disputed {
                order: "pi_1".into()
            })
        );
        let other = br#"{"type":"customer.created","data":{"object":{}}}"#;
        assert_eq!(
            parse_event(other),
            Ok(Event::Ignored("customer.created".into()))
        );
        assert!(parse_event(b"nope").is_err());
    }

    #[test]
    fn checkout_form_carries_owner_tax_and_price() {
        let checkout = Checkout {
            product: "cool-car",
            name: "Cool car & trailer",
            owner: "0123456789abcdef0123456789abcdef",
            currency: Currency::Nok,
            amount: 4900,
            success_url: "https://sare.example/ok",
            cancel_url: "https://sare.example/cancel",
        };
        let form = checkout.form();
        let get = |k: &str| {
            form.iter()
                .find(|(key, _)| key == k)
                .map(|(_, v)| v.as_str())
        };
        assert_eq!(get("line_items[0][price_data][unit_amount]"), Some("4900"));
        assert_eq!(get("line_items[0][price_data][currency]"), Some("nok"));
        assert_eq!(
            get("line_items[0][price_data][tax_behavior]"),
            Some("inclusive")
        );
        assert_eq!(get("automatic_tax[enabled]"), Some("true"));
        assert_eq!(
            get("payment_intent_data[metadata][product]"),
            Some("cool-car")
        );
        assert_eq!(get("metadata[owner]"), get("client_reference_id"));
        let usd = Checkout {
            currency: Currency::Usd,
            ..checkout
        };
        let form = usd.form();
        assert!(form.contains(&(
            "line_items[0][price_data][tax_behavior]".into(),
            "exclusive".into()
        )));
        let body = encode_form(&[("a[b]".into(), "Cool car & trailer".into())]);
        assert_eq!(body, "a%5Bb%5D=Cool%20car%20%26%20trailer");
    }

    #[test]
    fn creator_share_takes_cut_and_fee_from_the_price_without_vat() {
        // 49 kr incl. 25 % VAT = 39.20 kr without VAT; 5 % cut = 1.96 kr.
        assert_eq!(creator_share(3920, 5, 300), 3920 - 196 - 300);
        assert_eq!(creator_share(3920, 10, 300), 3920 - 392 - 300);
        assert_eq!(creator_share(10, 5, 0), 9); // a 0.5 cut rounds up to 1
        assert_eq!(creator_share(100, 5, 500), 0);
    }
}
