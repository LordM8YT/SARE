//! SARE Marketplace listing data (docs/MARKETPLACE.md, step M1).
//!
//! A catalog entry may carry a [`Price`], what [`Kind`] of product it is and
//! up to [`MAX_PREVIEWS`] preview pictures. Prices are always real money,
//! shown with the currency, never a virtual currency. Nothing can be bought
//! yet: SARE Client shows a priced product as "Coming soon" and never
//! downloads it.
use serde::{Deserialize, Serialize};

/// Preview pictures one product may show.
pub const MAX_PREVIEWS: usize = 4;

/// A price in each currency the creator sells in, in minor units (øre,
/// cents), including VAT. At least one must be set.
#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct Price {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub nok: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub eur: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub usd: Option<u32>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Currency {
    Nok,
    Eur,
    Usd,
}
impl Currency {
    pub const ALL: [Currency; 3] = [Currency::Nok, Currency::Eur, Currency::Usd];
    /// Lowest and highest price in minor units: 10–2,000 kr, and about
    /// the same in euro and dollars.
    pub fn range(self) -> (u32, u32) {
        match self {
            Currency::Nok => (1_000, 200_000),
            Currency::Eur | Currency::Usd => (100, 20_000),
        }
    }
    /// `amount` (minor units) as a buyer reads it: `49 kr`, `49,50 kr`,
    /// `€4.99`, `$5`.
    pub fn format(self, amount: u32) -> String {
        let (whole, cents) = (amount / 100, amount % 100);
        match self {
            Currency::Nok if cents == 0 => format!("{} kr", group(whole, '\u{a0}')),
            Currency::Nok => format!("{},{cents:02} kr", group(whole, '\u{a0}')),
            Currency::Eur | Currency::Usd => {
                let sign = if self == Currency::Eur { '€' } else { '$' };
                if cents == 0 {
                    format!("{sign}{}", group(whole, ','))
                } else {
                    format!("{sign}{}.{cents:02}", group(whole, ','))
                }
            }
        }
    }
}
fn group(n: u32, sep: char) -> String {
    let digits = n.to_string();
    let mut out = String::new();
    for (i, d) in digits.chars().enumerate() {
        if i > 0 && (digits.len() - i).is_multiple_of(3) {
            out.push(sep);
        }
        out.push(d);
    }
    out
}

impl Price {
    pub fn get(&self, currency: Currency) -> Option<u32> {
        match currency {
            Currency::Nok => self.nok,
            Currency::Eur => self.eur,
            Currency::Usd => self.usd,
        }
    }
    /// At least one currency, each within its [`Currency::range`].
    pub fn valid(&self) -> bool {
        let mut any = false;
        for currency in Currency::ALL {
            if let Some(amount) = self.get(currency) {
                let (low, high) = currency.range();
                if !(low..=high).contains(&amount) {
                    return false;
                }
                any = true;
            }
        }
        any
    }
    /// Every price set, for example `49 kr · €4.49 · $4.99`.
    pub fn label(&self) -> String {
        Currency::ALL
            .iter()
            .filter_map(|&c| self.get(c).map(|a| c.format(a)))
            .collect::<Vec<_>>()
            .join(" · ")
    }
}

/// What a product is. Discover only lists worlds today; the other kinds are
/// for the marketplace steps that follow.
#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    #[default]
    World,
    Asset,
    Script,
}

/// `https://` preview pictures, at most [`MAX_PREVIEWS`].
pub fn valid_previews(previews: &[String]) -> bool {
    previews.len() <= MAX_PREVIEWS
        && previews.iter().all(|p| {
            p.starts_with("https://") && p.len() <= 300 && !p.chars().any(char::is_control)
        })
}

// ---------------------------------------------------------------------------
// Purchases and downloads (step M2). Buyers have no accounts: a purchase
// belongs to a SARE ID owner tag ([`crate::worlds::owner_of`]). Paid files and
// purchase records live in a private bucket; the directory hands an owner a
// link that works for [`LINK_SECONDS`].
// ---------------------------------------------------------------------------

const SIGN_DOMAIN: &str = "sare-market-v1";
/// How long a download link works.
pub const LINK_SECONDS: u64 = 300;

/// What a buyer signs to get a download link for a product they own.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Download {
    /// SARE ID public key, hex.
    pub key: String,
    /// Unix seconds when sent.
    pub time: u64,
    pub product: String,
}
/// What a directory admin signs to give (or take back) a product by hand,
/// for example a free copy or a refund handled outside Stripe. Stripe's
/// webhook (step M3) will call `Market::set_purchase` directly.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Grant {
    pub key: String,
    pub time: u64,
    /// Owner tag of the buyer.
    pub owner: String,
    pub product: String,
    /// Order reference, for example a Stripe Checkout Session id.
    pub order: String,
    #[serde(default)]
    pub revoke: bool,
}
/// What a directory admin signs to take a product down after a valid
/// report or copyright claim (or to restore it). While it is down nobody
/// gets a new download link and its creator's payouts are held (step M3).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Takedown {
    pub key: String,
    pub time: u64,
    pub product: String,
    /// Why, for the record, for example the report's issue number.
    pub reason: String,
    #[serde(default)]
    pub restore: bool,
}
/// What a creator signs in Studio to get paid: the directory creates (once)
/// a Stripe connected account for their SARE ID and answers a link to
/// Stripe's hosted onboarding, where they add their bank account.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Onboard {
    pub key: String,
    pub time: u64,
    /// Where Stripe reaches the creator; required for a connected account.
    pub email: String,
    /// ISO 3166-1 alpha-2, for example `NO`.
    pub country: String,
}
/// The directory's answer to an [`Onboard`].
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct OnboardLink {
    /// Stripe's onboarding page; single use, expires in minutes.
    pub url: String,
    /// The connected account (`acct_…`) payouts go to.
    pub account: String,
    /// Whether the account can already receive transfers.
    pub ready: bool,
}
/// A creator's connected account, `creators/<owner>.json` in the bucket.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct CreatorRecord {
    pub account: String,
    pub updated: u64,
}
/// A takedown record, `takedowns/<product>.json` in the bucket.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct TakedownRecord {
    pub reason: String,
    /// False once restored.
    pub active: bool,
    pub updated: u64,
}
/// One purchase record, `purchases/<owner>/<product>.json` in the bucket.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Purchase {
    pub product: String,
    pub order: String,
    /// False after a refund or chargeback.
    pub active: bool,
    pub updated: u64,
}
/// Who an order (Stripe PaymentIntent) belongs to, `orders/<order>.json`.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct OrderRecord {
    pub owner: String,
    pub product: String,
    /// Set by a full refund or a chargeback; the order is never granted again.
    pub revoked: bool,
    pub updated: u64,
    /// What the buyer paid less VAT, in minor units of `currency`: the base
    /// for SARE's cut and the creator's share.
    #[serde(default)]
    pub net: i64,
    #[serde(default)]
    pub currency: String,
    /// Unix seconds of the payment; the creator is paid
    /// [`REFUND_WINDOW`] later.
    #[serde(default)]
    pub paid: u64,
    /// The Stripe transfer that paid the creator, once sent.
    #[serde(default)]
    pub transfer: Option<String>,
}
/// How long after a sale the creator's share waits, so a refund for an
/// item that does not work (MARKETPLACE.md, decision 5) costs them nothing.
pub const REFUND_WINDOW: u64 = 48 * 3600;
/// SARE's cut at launch, in percent of the price without VAT.
pub const LAUNCH_CUT_PERCENT: u32 = 5;
/// The current file of a paid product, `products/<product>.json`.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ProductFile {
    /// Object key of the ZIP in the bucket.
    pub zip: String,
    pub sha256: String,
    pub bytes: u64,
    pub version: String,
    /// Shown on Stripe Checkout and the receipt.
    #[serde(default)]
    pub name: String,
    /// What the product costs; Checkout only sells products with a price.
    #[serde(default)]
    pub price: Price,
    /// The creator's Stripe connected account (`acct_…`) that receives
    /// their share. When empty, the account the `creator` SARE ID set up
    /// through Get paid is used; with neither it is SARE's own product.
    #[serde(default)]
    pub creator_account: String,
    /// The creator's SARE ID owner tag.
    #[serde(default)]
    pub creator: String,
}
/// The directory's answer to a checkout request: a Stripe Checkout page to
/// open in the browser.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct CheckoutLink {
    pub url: String,
}
/// Currencies Checkout offers today. Decision 6 in docs/MARKETPLACE.md:
/// NOK for buyers in Norway only, until SARE is registered for MVA and the
/// EU's OSS scheme.
pub const SELLING_CURRENCIES: [Currency; 1] = [Currency::Nok];
/// The directory's answer to a [`Download`].
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct DownloadLink {
    pub url: String,
    pub sha256: String,
    pub bytes: u64,
    pub version: String,
    /// Unix seconds after which `url` stops working.
    pub expires: u64,
}

fn message(payload: &str) -> Vec<u8> {
    format!("{SIGN_DOMAIN}\n{payload}").into_bytes()
}
fn sign_value(key: &ed25519_dalek::SigningKey, value: &impl Serialize) -> crate::directory::Signed {
    use ed25519_dalek::Signer;
    let payload = serde_json::to_string(value).expect("a request serializes");
    let signature = crate::identity::hex(&key.sign(&message(&payload)).to_bytes());
    crate::directory::Signed { payload, signature }
}
pub fn sign_download(
    key: &ed25519_dalek::SigningKey,
    download: &Download,
) -> crate::directory::Signed {
    sign_value(key, download)
}
pub fn sign_grant(key: &ed25519_dalek::SigningKey, grant: &Grant) -> crate::directory::Signed {
    sign_value(key, grant)
}
pub fn sign_onboard(
    key: &ed25519_dalek::SigningKey,
    onboard: &Onboard,
) -> crate::directory::Signed {
    sign_value(key, onboard)
}
/// A plausible e-mail address for Stripe's `contact_email`.
pub fn valid_email(email: &str) -> bool {
    let email = email.trim();
    let mut parts = email.splitn(2, '@');
    let (user, host) = (parts.next().unwrap_or(""), parts.next().unwrap_or(""));
    email.len() <= 200
        && !user.is_empty()
        && host.contains('.')
        && !host.starts_with('.')
        && !host.ends_with('.')
        && !email.chars().any(|c| c.is_whitespace() || c.is_control())
}
pub fn sign_takedown(
    key: &ed25519_dalek::SigningKey,
    takedown: &Takedown,
) -> crate::directory::Signed {
    sign_value(key, takedown)
}
/// An owner tag as the catalog writes it: 32 lowercase hex digits.
#[cfg_attr(not(feature = "directory"), allow(dead_code))]
fn valid_owner(owner: &str) -> bool {
    owner.len() == 32
        && owner
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

#[cfg(feature = "directory")]
mod service {
    use super::*;
    use crate::directory::{friend_code, Signed};
    use crate::identity::unhex;
    use ed25519_dalek::{Signature, Verifier, VerifyingKey};
    use std::collections::HashSet;

    const CLOCK_SLACK: u64 = 300;
    const MAX_REQUEST: usize = 4 * 1024;
    const MAX_RECORD: u64 = 64 * 1024;
    /// Orders whose creator is not paid yet (JSON list of PaymentIntent ids).
    const PENDING: &str = "payouts/pending.json";

    /// Private storage for paid files and purchase records.
    pub trait Blobs: Send + Sync {
        /// The object at `key`, or `None` when there is none.
        fn get(&self, key: &str) -> Result<Option<Vec<u8>>, String>;
        fn put(&self, key: &str, data: &[u8]) -> Result<(), String>;
        /// A link anyone holding it may GET `key` with until `now + ttl`.
        fn link(&self, key: &str, now: u64, ttl: u64) -> String;
    }

    /// Where Checkout Sessions are created. [`StripeApi`] in production.
    pub trait Payments: Send + Sync {
        /// `POST /v1/checkout/sessions` with `form`; answers the page URL.
        fn create_checkout(&self, form: &[(String, String)]) -> Result<String, String>;
        /// The charge of PaymentIntent `order` and Stripe's fee for it.
        fn charge_of(&self, order: &str) -> Result<Charge, String> {
            Err(format!("No charge lookup for {order}"))
        }
        /// `POST /v1/transfers` with `form`, sent once per `idempotency`
        /// key however often it is retried; answers the transfer id.
        fn transfer(&self, form: &[(String, String)], idempotency: &str) -> Result<String, String> {
            let _ = (form, idempotency);
            Err("Transfers are not supported here".into())
        }
        /// Take a transfer back in full (refund or chargeback).
        fn reverse_transfer(&self, transfer: &str, idempotency: &str) -> Result<(), String> {
            let _ = idempotency;
            Err(format!("Cannot reverse {transfer} here"))
        }
        /// Create a connected account that can receive transfers (Accounts
        /// v2, recipient configuration, Express Dashboard); answers its id.
        fn create_recipient(&self, email: &str, country: &str) -> Result<String, String> {
            let _ = (email, country);
            Err("Creator accounts are not supported here".into())
        }
        /// A single-use link to Stripe's hosted onboarding for `account`.
        fn onboarding_link(&self, account: &str, return_url: &str) -> Result<String, String> {
            let _ = (account, return_url);
            Err("Onboarding is not supported here".into())
        }
        /// Whether `account` can receive transfers yet.
        fn transfers_ready(&self, account: &str) -> Result<bool, String> {
            let _ = account;
            Ok(false)
        }
    }
    /// The API version for `/v2` calls (the account's default for `/v1`).
    const STRIPE_V2_VERSION: &str = "2026-11-18.endive";
    /// A buyer's charge, as a creator's transfer needs it.
    #[derive(Clone, Debug, PartialEq)]
    pub struct Charge {
        pub id: String,
        /// Stripe's fee in minor units of `fee_currency`.
        pub fee: i64,
        pub fee_currency: String,
    }

    /// Stripe's API with a secret (preferably restricted) key.
    pub struct StripeApi {
        secret_key: String,
        agent: ureq::Agent,
    }
    impl StripeApi {
        pub fn new(secret_key: String) -> Self {
            let agent = ureq::Agent::config_builder()
                .http_status_as_error(false)
                .timeout_global(Some(std::time::Duration::from_secs(30)))
                .build()
                .into();
            Self { secret_key, agent }
        }
    }
    impl StripeApi {
        /// Call the API and read its JSON answer with the HTTP status.
        fn call(
            &self,
            path: &str,
            form: Option<&[(String, String)]>,
            idempotency: Option<&str>,
        ) -> Result<(u16, serde_json::Value), String> {
            let url = format!("https://api.stripe.com{path}");
            let auth = format!("Bearer {}", self.secret_key);
            let result = match form {
                Some(form) => {
                    let mut request = self
                        .agent
                        .post(&url)
                        .header("Authorization", &auth)
                        .header("Content-Type", "application/x-www-form-urlencoded");
                    if let Some(key) = idempotency {
                        request = request.header("Idempotency-Key", key);
                    }
                    request.send(crate::stripe::encode_form(form).as_bytes())
                }
                None => self.agent.get(&url).header("Authorization", &auth).call(),
            };
            let mut response = result.map_err(|e| format!("Stripe is unreachable: {e}"))?;
            let status = response.status().as_u16();
            let body = response
                .body_mut()
                .with_config()
                .limit(MAX_RECORD)
                .read_to_vec()
                .map_err(|e| format!("Stripe answer broke off: {e}"))?;
            Ok((status, serde_json::from_slice(&body).unwrap_or_default()))
        }
    }
    impl StripeApi {
        /// A `/v2` call: JSON in and out, with the API version header.
        fn call_v2(
            &self,
            path: &str,
            body: Option<&serde_json::Value>,
        ) -> Result<(u16, serde_json::Value), String> {
            let url = format!("https://api.stripe.com{path}");
            let auth = format!("Bearer {}", self.secret_key);
            let result = match body {
                Some(body) => self
                    .agent
                    .post(&url)
                    .header("Authorization", &auth)
                    .header("Stripe-Version", STRIPE_V2_VERSION)
                    .header("Content-Type", "application/json")
                    .send(body.to_string().as_bytes()),
                None => self
                    .agent
                    .get(&url)
                    .header("Authorization", &auth)
                    .header("Stripe-Version", STRIPE_V2_VERSION)
                    .call(),
            };
            let mut response = result.map_err(|e| format!("Stripe is unreachable: {e}"))?;
            let status = response.status().as_u16();
            let data = response
                .body_mut()
                .with_config()
                .limit(MAX_RECORD)
                .read_to_vec()
                .map_err(|e| format!("Stripe answer broke off: {e}"))?;
            Ok((status, serde_json::from_slice(&data).unwrap_or_default()))
        }
    }
    impl Payments for StripeApi {
        fn create_recipient(&self, email: &str, country: &str) -> Result<String, String> {
            let (status, body) = self.call_v2(
                "/v2/core/accounts",
                Some(&crate::stripe::recipient_account(email, country)),
            )?;
            match body["id"].as_str() {
                Some(id) if status == 200 => Ok(id.to_owned()),
                _ => {
                    eprintln!("Stripe account create failed ({status}): {body}");
                    Err(format!(
                        "Stripe refused the account: {}",
                        body["error"]["message"]
                            .as_str()
                            .unwrap_or("try again later")
                    ))
                }
            }
        }
        fn onboarding_link(&self, account: &str, return_url: &str) -> Result<String, String> {
            let (status, body) = self.call_v2(
                "/v2/core/account_links",
                Some(&crate::stripe::onboarding_link(account, return_url)),
            )?;
            match body["url"].as_str() {
                Some(url) if status == 200 => Ok(url.to_owned()),
                _ => {
                    eprintln!("Stripe account link failed ({status}): {body}");
                    Err("Stripe onboarding is unavailable right now; try again later".into())
                }
            }
        }
        fn transfers_ready(&self, account: &str) -> Result<bool, String> {
            let (status, body) = self.call_v2(
                &format!("/v2/core/accounts/{account}?include=configuration.recipient"),
                None,
            )?;
            if status != 200 {
                return Err(format!("Stripe account lookup failed ({status})"));
            }
            Ok(
                body["configuration"]["recipient"]["capabilities"]["stripe_balance"]
                    ["stripe_transfers"]["status"]
                    .as_str()
                    == Some("active"),
            )
        }
        fn create_checkout(&self, form: &[(String, String)]) -> Result<String, String> {
            let (status, body) = self.call("/v1/checkout/sessions", Some(form), None)?;
            match body.get("url").and_then(|u| u.as_str()) {
                Some(url) if status == 200 => Ok(url.to_owned()),
                _ => {
                    eprintln!("Stripe checkout failed ({status}): {body}");
                    Err("Payments are unavailable right now; try again later".into())
                }
            }
        }
        fn charge_of(&self, order: &str) -> Result<Charge, String> {
            let (status, body) = self.call(
                &format!("/v1/payment_intents/{order}?expand[]=latest_charge.balance_transaction"),
                None,
                None,
            )?;
            let charge = &body["latest_charge"];
            let balance = &charge["balance_transaction"];
            match (
                charge["id"].as_str(),
                balance["fee"].as_i64(),
                balance["currency"].as_str(),
            ) {
                (Some(id), Some(fee), Some(currency)) if status == 200 => Ok(Charge {
                    id: id.to_owned(),
                    fee,
                    fee_currency: currency.to_owned(),
                }),
                _ => Err(format!(
                    "No settled charge for {order} yet ({status}): {}",
                    body["error"]["message"].as_str().unwrap_or("")
                )),
            }
        }
        fn transfer(&self, form: &[(String, String)], idempotency: &str) -> Result<String, String> {
            let (status, body) = self.call("/v1/transfers", Some(form), Some(idempotency))?;
            match body["id"].as_str() {
                Some(id) if status == 200 => Ok(id.to_owned()),
                _ => Err(format!(
                    "Transfer refused ({status}): {}",
                    body["error"]["message"].as_str().unwrap_or("")
                )),
            }
        }
        fn reverse_transfer(&self, transfer: &str, idempotency: &str) -> Result<(), String> {
            let (status, body) = self.call(
                &format!("/v1/transfers/{transfer}/reversals"),
                Some(&[]),
                Some(idempotency),
            )?;
            if status == 200 {
                Ok(())
            } else {
                Err(format!(
                    "Reversal refused ({status}): {}",
                    body["error"]["message"].as_str().unwrap_or("")
                ))
            }
        }
    }

    /// An S3-compatible bucket (Cloudflare R2 for the official directory),
    /// reached only through presigned URLs.
    pub struct S3Blobs {
        bucket: crate::s3::Bucket,
        agent: ureq::Agent,
    }
    impl S3Blobs {
        pub fn new(bucket: crate::s3::Bucket) -> Self {
            let agent = ureq::Agent::config_builder()
                .http_status_as_error(false)
                .timeout_global(Some(std::time::Duration::from_secs(30)))
                .build()
                .into();
            Self { bucket, agent }
        }
    }
    fn unix_now() -> u64 {
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0)
    }
    fn refused(method: &str, key: &str, status: u16) -> String {
        eprintln!("market storage: {method} {key} failed: {status}");
        "Storage refused the request; try again later".into()
    }
    impl Blobs for S3Blobs {
        fn get(&self, key: &str) -> Result<Option<Vec<u8>>, String> {
            let url = self.bucket.presign("GET", key, unix_now(), 60);
            let mut response = self
                .agent
                .get(&url)
                .call()
                .map_err(|e| format!("Storage is unreachable: {e}"))?;
            match response.status().as_u16() {
                200 => response
                    .body_mut()
                    .with_config()
                    .limit(MAX_RECORD)
                    .read_to_vec()
                    .map(Some)
                    .map_err(|e| format!("Storage answer broke off: {e}")),
                404 => Ok(None),
                status => Err(refused("GET", key, status)),
            }
        }
        fn put(&self, key: &str, data: &[u8]) -> Result<(), String> {
            let url = self.bucket.presign("PUT", key, unix_now(), 60);
            let response = self
                .agent
                .put(&url)
                .send(data)
                .map_err(|e| format!("Storage is unreachable: {e}"))?;
            match response.status().as_u16() {
                200 | 201 | 204 => Ok(()),
                status => Err(refused("PUT", key, status)),
            }
        }
        fn link(&self, key: &str, now: u64, ttl: u64) -> String {
            self.bucket.presign("GET", key, now, ttl)
        }
    }

    /// Bucket contents in memory, for tests and local runs.
    #[derive(Default)]
    pub struct MemoryBlobs(pub std::sync::Mutex<std::collections::HashMap<String, Vec<u8>>>);
    impl Blobs for MemoryBlobs {
        fn get(&self, key: &str) -> Result<Option<Vec<u8>>, String> {
            Ok(self.0.lock().unwrap().get(key).cloned())
        }
        fn put(&self, key: &str, data: &[u8]) -> Result<(), String> {
            self.0.lock().unwrap().insert(key.into(), data.to_vec());
            Ok(())
        }
        fn link(&self, key: &str, now: u64, ttl: u64) -> String {
            format!("https://bucket.example/{key}?until={}", now + ttl)
        }
    }
    impl<T: Blobs> Blobs for std::sync::Arc<T> {
        fn get(&self, key: &str) -> Result<Option<Vec<u8>>, String> {
            (**self).get(key)
        }
        fn put(&self, key: &str, data: &[u8]) -> Result<(), String> {
            (**self).put(key, data)
        }
        fn link(&self, key: &str, now: u64, ttl: u64) -> String {
            (**self).link(key, now, ttl)
        }
    }

    fn verify<T: for<'de> Deserialize<'de>>(
        signed: &Signed,
        key_of: impl Fn(&T) -> (&str, u64),
        now: u64,
    ) -> Result<(T, VerifyingKey), String> {
        if signed.payload.len() > MAX_REQUEST {
            return Err("Request too large".into());
        }
        let request: T = serde_json::from_str(&signed.payload).map_err(|_| "Invalid request")?;
        let (key, time) = key_of(&request);
        let key = unhex::<32>(key)
            .and_then(|k| VerifyingKey::from_bytes(&k).ok())
            .ok_or("Invalid SARE ID")?;
        let signature = unhex::<64>(&signed.signature).ok_or("Invalid signature")?;
        key.verify(
            &message(&signed.payload),
            &Signature::from_bytes(&signature),
        )
        .map_err(|_| "Signature check failed")?;
        if time.abs_diff(now) > CLOCK_SLACK {
            return Err("Your clock is off by more than five minutes".into());
        }
        Ok((request, key))
    }

    /// The marketplace side of the directory: who owns what, and links to
    /// what they own.
    pub struct Market {
        blobs: Box<dyn Blobs>,
        admins: HashSet<String>,
        /// The webhook signing secret (`whsec_...`) once Stripe is set up.
        stripe_webhook_secret: Option<String>,
        /// Checkout, and the page Stripe sends the buyer back to.
        payments: Option<(Box<dyn Payments>, String)>,
        /// SARE's cut in percent of the price without VAT.
        cut_percent: u32,
        /// Serialises edits of `payouts/pending.json`.
        pending: std::sync::Mutex<()>,
    }
    impl Market {
        /// `admins` are friend codes that may grant and revoke by hand.
        pub fn new(blobs: Box<dyn Blobs>, admins: impl IntoIterator<Item = String>) -> Self {
            Self {
                blobs,
                admins: admins
                    .into_iter()
                    .filter_map(|c| crate::directory::normalize_code(&c))
                    .collect(),
                stripe_webhook_secret: None,
                payments: None,
                cut_percent: LAUNCH_CUT_PERCENT,
                pending: std::sync::Mutex::new(()),
            }
        }
        /// Take `percent` of each sale instead of [`LAUNCH_CUT_PERCENT`].
        pub fn with_cut(mut self, percent: u32) -> Self {
            self.cut_percent = percent.min(100);
            self
        }
        /// Sell through Stripe Checkout; buyers come back to `return_url`.
        pub fn with_payments(mut self, payments: Box<dyn Payments>, return_url: String) -> Self {
            self.payments = Some((payments, return_url));
            self
        }
        /// Whether Checkout is on.
        pub fn takes_payments(&self) -> bool {
            self.payments.is_some()
        }
        /// A Stripe Checkout page for the signer to buy `product`, in NOK.
        pub fn checkout(&self, signed: &Signed, now: u64) -> Result<CheckoutLink, String> {
            let (payments, return_url) = self
                .payments
                .as_ref()
                .ok_or("Nothing can be bought here yet")?;
            let (request, key) = verify::<Download>(signed, |d| (&d.key, d.time), now)?;
            let owner = crate::worlds::owner_of(&key);
            if !crate::resources::valid_pack_id(&request.product) {
                return Err("Invalid product id".into());
            }
            if self.owns(&owner, &request.product)? {
                return Err("You already own this".into());
            }
            if self.taken_down(&request.product)? {
                return Err("This product is not for sale".into());
            }
            let file = self
                .blobs
                .get(&format!("products/{}.json", request.product))?
                .and_then(|data| serde_json::from_slice::<ProductFile>(&data).ok())
                .ok_or("This product is not for sale")?;
            let (currency, amount) = SELLING_CURRENCIES
                .iter()
                .find_map(|&c| file.price.get(c).map(|a| (c, a)))
                .ok_or("This product is not for sale in NOK yet")?;
            let (low, high) = currency.range();
            if !(low..=high).contains(&amount) {
                return Err("This product's price is out of range".into());
            }
            let name = if file.name.trim().is_empty() {
                request.product.as_str()
            } else {
                file.name.trim()
            };
            let form = crate::stripe::Checkout {
                product: &request.product,
                name,
                owner: &owner,
                currency,
                amount,
                success_url: return_url,
                cancel_url: return_url,
            }
            .form();
            Ok(CheckoutLink {
                url: payments.create_checkout(&form)?,
            })
        }
        /// Accept Stripe webhooks signed with `secret` (`STRIPE_WEBHOOK_SECRET`).
        pub fn with_stripe_webhook(mut self, secret: String) -> Self {
            self.stripe_webhook_secret = Some(secret);
            self
        }
        /// Whether Stripe webhooks are accepted.
        pub fn takes_stripe(&self) -> bool {
            self.stripe_webhook_secret.is_some()
        }
        /// A Stripe webhook: check the `Stripe-Signature` header against the
        /// raw body, then apply the event.
        pub fn stripe_webhook(
            &self,
            payload: &[u8],
            signature: &str,
            now: u64,
        ) -> Result<String, String> {
            let secret = self
                .stripe_webhook_secret
                .as_deref()
                .ok_or("This directory does not take Stripe payments")?;
            crate::stripe::verify_signature(payload, signature, secret, now)?;
            self.apply_stripe(&crate::stripe::parse_event(payload)?, now)
        }
        fn purchase_key(owner: &str, product: &str) -> String {
            format!("purchases/{owner}/{product}.json")
        }
        /// Record that `owner` bought `product` (or lost it after a refund).
        /// Stripe's webhook calls this in step M3.
        pub fn set_purchase(
            &self,
            owner: &str,
            product: &str,
            order: &str,
            active: bool,
            now: u64,
        ) -> Result<(), String> {
            if !valid_owner(owner) {
                return Err("Invalid owner".into());
            }
            if !crate::resources::valid_pack_id(product) {
                return Err("Invalid product id".into());
            }
            if order.is_empty() || order.len() > 100 || order.chars().any(char::is_control) {
                return Err("Invalid order reference".into());
            }
            let record = Purchase {
                product: product.into(),
                order: order.into(),
                active,
                updated: now,
            };
            let data = serde_json::to_vec(&record).map_err(|e| e.to_string())?;
            self.blobs.put(&Self::purchase_key(owner, product), &data)
        }
        /// Whether `owner` holds an active purchase of `product`.
        pub fn owns(&self, owner: &str, product: &str) -> Result<bool, String> {
            if !valid_owner(owner) || !crate::resources::valid_pack_id(product) {
                return Ok(false);
            }
            Ok(match self.blobs.get(&Self::purchase_key(owner, product))? {
                Some(data) => serde_json::from_slice::<Purchase>(&data)
                    .map(|p| p.active && p.product == product)
                    .unwrap_or(false),
                None => false,
            })
        }
        /// Whether `product` is taken down. Step M3 holds the creator's
        /// payouts for it while this is true.
        pub fn taken_down(&self, product: &str) -> Result<bool, String> {
            if !crate::resources::valid_pack_id(product) {
                return Ok(false);
            }
            Ok(
                match self.blobs.get(&format!("takedowns/{product}.json"))? {
                    Some(data) => serde_json::from_slice::<TakedownRecord>(&data)
                        .map(|t| t.active)
                        // A record that cannot be read errs on the safe side.
                        .unwrap_or(true),
                    None => false,
                },
            )
        }
        /// Take a product down or restore it; directory admins only.
        pub fn takedown(&self, signed: &Signed, now: u64) -> Result<String, String> {
            let (request, key) = verify::<Takedown>(signed, |t| (&t.key, t.time), now)?;
            if !self.admins.contains(&friend_code(&key)) {
                return Err("Only directory admins can do that".into());
            }
            if !crate::resources::valid_pack_id(&request.product) {
                return Err("Invalid product id".into());
            }
            let reason: String = request
                .reason
                .chars()
                .filter(|c| !c.is_control())
                .take(300)
                .collect();
            if reason.trim().is_empty() && !request.restore {
                return Err("Say why it is taken down".into());
            }
            let record = TakedownRecord {
                reason,
                active: !request.restore,
                updated: now,
            };
            let data = serde_json::to_vec(&record).map_err(|e| e.to_string())?;
            self.blobs
                .put(&format!("takedowns/{}.json", request.product), &data)?;
            Ok(if request.restore {
                "The product is available again".into()
            } else {
                "The product is taken down; no new downloads, payouts held".into()
            })
        }
        /// A short-lived link to the product's current file, for its owner.
        pub fn download(&self, signed: &Signed, now: u64) -> Result<DownloadLink, String> {
            let (request, key) = verify::<Download>(signed, |d| (&d.key, d.time), now)?;
            let owner = crate::worlds::owner_of(&key);
            if !self.owns(&owner, &request.product)? {
                return Err("You have not bought this".into());
            }
            if self.taken_down(&request.product)? {
                return Err(
                    "This item was taken down after a report and cannot be downloaded now".into(),
                );
            }
            let file = self
                .blobs
                .get(&format!("products/{}.json", request.product))?
                .and_then(|data| serde_json::from_slice::<ProductFile>(&data).ok())
                .ok_or("This product has no file yet; try again later")?;
            Ok(DownloadLink {
                url: self.blobs.link(&file.zip, now, LINK_SECONDS),
                sha256: file.sha256,
                bytes: file.bytes,
                version: file.version,
                expires: now + LINK_SECONDS,
            })
        }
        /// Grant or revoke by hand; directory admins only.
        pub fn grant(&self, signed: &Signed, now: u64) -> Result<String, String> {
            let (grant, key) = verify::<Grant>(signed, |g| (&g.key, g.time), now)?;
            if !self.admins.contains(&friend_code(&key)) {
                return Err("Only directory admins can do that".into());
            }
            self.set_purchase(
                &grant.owner,
                &grant.product,
                &grant.order,
                !grant.revoke,
                now,
            )?;
            Ok(if grant.revoke {
                "Purchase revoked".into()
            } else {
                "Purchase granted".into()
            })
        }
        fn order_key(order: &str) -> Result<String, String> {
            if order.is_empty()
                || order.len() > 100
                || !order.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
            {
                return Err("Invalid order reference".into());
            }
            Ok(format!("orders/{order}.json"))
        }
        /// Apply a Stripe webhook event whose signature was already checked
        /// (step M3). A paid Checkout grants the product and remembers the
        /// order in `orders/<payment intent>.json`, so a later full refund or
        /// chargeback can find and revoke it. Stripe retries and may deliver
        /// out of order: a revoked order is never granted again by a late
        /// "paid" event.
        pub fn apply_stripe(
            &self,
            event: &crate::stripe::Event,
            now: u64,
        ) -> Result<String, String> {
            use crate::stripe::Event;
            match event {
                Event::Paid {
                    order,
                    owner,
                    product,
                    currency,
                    total,
                    tax,
                    ..
                } => {
                    let key = Self::order_key(order)?;
                    if !valid_owner(owner) || !crate::resources::valid_pack_id(product) {
                        return Err("Invalid owner or product in Checkout metadata".into());
                    }
                    if let Some(record) = self.order_record(&key)? {
                        if record.revoked {
                            return Ok(format!("Order {order} was already revoked"));
                        }
                    }
                    let earlier = self.order_record(&key)?;
                    let record = OrderRecord {
                        owner: owner.clone(),
                        product: product.clone(),
                        revoked: false,
                        updated: now,
                        net: (total - tax).max(0),
                        currency: currency.clone(),
                        // A retried event keeps the first payment time.
                        paid: earlier.as_ref().map_or(now, |r| r.paid),
                        transfer: earlier.and_then(|r| r.transfer),
                    };
                    let data = serde_json::to_vec(&record).map_err(|e| e.to_string())?;
                    self.blobs.put(&key, &data)?;
                    self.set_purchase(owner, product, order, true, now)?;
                    if record.transfer.is_none() {
                        self.edit_pending(|list| {
                            if !list.contains(order) {
                                list.push(order.clone());
                            }
                        })?;
                    }
                    Ok(format!("Granted {product}"))
                }
                Event::Refunded { order } | Event::Disputed { order } => {
                    let key = Self::order_key(order)?;
                    let Some(mut record) = self.order_record(&key)? else {
                        return Ok(format!("No purchase for order {order}"));
                    };
                    record.revoked = true;
                    record.updated = now;
                    let data = serde_json::to_vec(&record).map_err(|e| e.to_string())?;
                    self.blobs.put(&key, &data)?;
                    self.set_purchase(&record.owner, &record.product, order, false, now)?;
                    let mut message = format!("Revoked {}", record.product);
                    // Paid out already (a chargeback after 48 hours): take
                    // the creator's share back.
                    if let Some(transfer) = &record.transfer {
                        let reversed = match &self.payments {
                            Some((payments, _)) => payments
                                .reverse_transfer(transfer, &format!("sare-reverse-{order}")),
                            None => Err("Stripe is not set up".into()),
                        };
                        message += &match reversed {
                            Ok(()) => format!(", reversed {transfer}"),
                            Err(e) => format!(", REVERSE {transfer} BY HAND: {e}"),
                        };
                    }
                    Ok(message)
                }
                Event::Ignored(kind) => Ok(format!("Ignored {kind}")),
            }
        }
        /// Get paid: create (once) the creator's connected account and
        /// answer a fresh link to Stripe's hosted onboarding for it.
        pub fn onboard(&self, signed: &Signed, now: u64) -> Result<OnboardLink, String> {
            let (payments, return_url) = self
                .payments
                .as_ref()
                .ok_or("Payouts are not set up on this directory")?;
            let (request, key) = verify::<Onboard>(signed, |o| (&o.key, o.time), now)?;
            let owner = crate::worlds::owner_of(&key);
            let country = request.country.trim().to_ascii_uppercase();
            if country.len() != 2 || !country.bytes().all(|b| b.is_ascii_uppercase()) {
                return Err("Pick your country".into());
            }
            if !valid_email(&request.email) {
                return Err("Enter a valid e-mail address".into());
            }
            let record_key = format!("creators/{owner}.json");
            let existing = self
                .blobs
                .get(&record_key)?
                .and_then(|data| serde_json::from_slice::<CreatorRecord>(&data).ok());
            let account = match existing {
                Some(record) => record.account,
                None => {
                    let account = payments.create_recipient(request.email.trim(), &country)?;
                    let record = CreatorRecord {
                        account: account.clone(),
                        updated: now,
                    };
                    let data = serde_json::to_vec(&record).map_err(|e| e.to_string())?;
                    self.blobs.put(&record_key, &data)?;
                    account
                }
            };
            let ready = payments.transfers_ready(&account).unwrap_or(false);
            let url = payments.onboarding_link(&account, return_url)?;
            Ok(OnboardLink {
                url,
                account,
                ready,
            })
        }
        /// The connected account `owner` set up through Get paid.
        pub fn creator_account(&self, owner: &str) -> Result<Option<String>, String> {
            if !valid_owner(owner) {
                return Ok(None);
            }
            Ok(self
                .blobs
                .get(&format!("creators/{owner}.json"))?
                .and_then(|data| serde_json::from_slice::<CreatorRecord>(&data).ok())
                .map(|r| r.account))
        }
        /// Pay creators their share of every sale older than
        /// [`REFUND_WINDOW`] that was not refunded, disputed or taken down.
        /// The directory calls this every few minutes; each line it answers
        /// is one order's outcome, for the log.
        pub fn pay_creators(&self, now: u64) -> Result<Vec<String>, String> {
            let Some((payments, _)) = &self.payments else {
                return Ok(Vec::new());
            };
            let _guard = self.pending.lock().unwrap_or_else(|e| e.into_inner());
            let orders = self.read_pending()?;
            let mut keep = Vec::new();
            let mut log = Vec::new();
            for order in orders {
                match self.pay_creator(payments.as_ref(), &order, now) {
                    Ok(Some(line)) => log.push(line),
                    Ok(None) => keep.push(order),
                    Err(e) => {
                        log.push(format!("{order}: {e}; trying again later"));
                        keep.push(order);
                    }
                }
            }
            self.write_pending(&keep)?;
            Ok(log)
        }
        /// One pending order: `Ok(None)` keeps it waiting, `Ok(Some(..))` is
        /// done with it.
        fn pay_creator(
            &self,
            payments: &dyn Payments,
            order: &str,
            now: u64,
        ) -> Result<Option<String>, String> {
            let key = Self::order_key(order)?;
            let Some(mut record) = self.order_record(&key)? else {
                return Ok(Some(format!("{order}: no order record")));
            };
            if record.revoked || record.transfer.is_some() {
                return Ok(Some(format!("{order}: refunded or already paid")));
            }
            if now < record.paid + REFUND_WINDOW || self.taken_down(&record.product)? {
                return Ok(None);
            }
            let file = self
                .blobs
                .get(&format!("products/{}.json", record.product))?
                .and_then(|data| serde_json::from_slice::<ProductFile>(&data).ok())
                .ok_or("no product file")?;
            let linked = match file.creator_account.trim() {
                "" => self
                    .creator_account(file.creator.trim())?
                    .unwrap_or_default(),
                account => account.to_owned(),
            };
            let account = linked.as_str();
            if account.is_empty() {
                return Ok(Some(format!("{order}: SARE's own product, nobody to pay")));
            }
            if !account.starts_with("acct_") || account.len() > 64 {
                return Err(format!("invalid creator_account {account:?}"));
            }
            let charge = payments.charge_of(order)?;
            if !charge.fee_currency.eq_ignore_ascii_case(&record.currency) {
                return Err(format!(
                    "fee is in {}, sale in {}; pay by hand",
                    charge.fee_currency, record.currency
                ));
            }
            let amount = crate::stripe::creator_share(record.net, self.cut_percent, charge.fee);
            if amount <= 0 {
                return Ok(Some(format!("{order}: nothing left after cut and fees")));
            }
            let form = crate::stripe::transfer_form(
                amount,
                &record.currency,
                account,
                &charge.id,
                order,
                &record.product,
            );
            let transfer = payments.transfer(&form, &format!("sare-transfer-{order}"))?;
            record.transfer = Some(transfer.clone());
            record.updated = now;
            let data = serde_json::to_vec(&record).map_err(|e| e.to_string())?;
            self.blobs.put(&key, &data)?;
            Ok(Some(format!(
                "{order}: paid {amount} {} to {account} ({transfer})",
                record.currency
            )))
        }
        fn read_pending(&self) -> Result<Vec<String>, String> {
            Ok(self
                .blobs
                .get(PENDING)?
                .and_then(|data| serde_json::from_slice(&data).ok())
                .unwrap_or_default())
        }
        fn write_pending(&self, orders: &[String]) -> Result<(), String> {
            let data = serde_json::to_vec(orders).map_err(|e| e.to_string())?;
            self.blobs.put(PENDING, &data)
        }
        fn edit_pending(&self, edit: impl FnOnce(&mut Vec<String>)) -> Result<(), String> {
            let _guard = self.pending.lock().unwrap_or_else(|e| e.into_inner());
            let mut orders = self.read_pending()?;
            edit(&mut orders);
            self.write_pending(&orders)
        }
        fn order_record(&self, key: &str) -> Result<Option<OrderRecord>, String> {
            Ok(self
                .blobs
                .get(key)?
                .and_then(|data| serde_json::from_slice(&data).ok()))
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use crate::directory::sare_id;
        use std::sync::Arc;

        fn setup() -> (Market, Arc<MemoryBlobs>, ed25519_dalek::SigningKey) {
            let admin = sare_id("admin secret");
            let code = friend_code(&admin.verifying_key());
            let blobs = Arc::new(MemoryBlobs::default());
            let file = ProductFile {
                zip: "products/harbour-rp/abc.zip".into(),
                sha256: "ab".repeat(32),
                bytes: 1234,
                version: "1.0.0".into(),
                name: "Harbour RP".into(),
                price: Price {
                    nok: Some(4900),
                    eur: Some(449),
                    usd: None,
                },
                creator_account: "acct_creator1".into(),
                creator: String::new(),
            };
            blobs
                .put(
                    "products/harbour-rp.json",
                    &serde_json::to_vec(&file).unwrap(),
                )
                .unwrap();
            let market = Market::new(Box::new(blobs.clone()), [code]);
            (market, blobs, admin)
        }
        fn download(key: &ed25519_dalek::SigningKey, product: &str, time: u64) -> Signed {
            sign_download(
                key,
                &Download {
                    key: crate::identity::hex(key.verifying_key().as_bytes()),
                    time,
                    product: product.into(),
                },
            )
        }

        #[test]
        fn only_owners_get_short_lived_links() {
            let (market, _, _) = setup();
            let buyer = sare_id("buyer secret");
            let owner = crate::worlds::owner_of(&buyer.verifying_key());
            let now = 1_800_000_000;
            let err = market
                .download(&download(&buyer, "harbour-rp", now), now)
                .unwrap_err();
            assert_eq!(err, "You have not bought this");
            market
                .set_purchase(&owner, "harbour-rp", "cs_test_1", true, now)
                .unwrap();
            let link = market
                .download(&download(&buyer, "harbour-rp", now), now)
                .unwrap();
            assert_eq!(
                link.url,
                "https://bucket.example/products/harbour-rp/abc.zip?until=1800000300"
            );
            assert_eq!((link.bytes, link.expires), (1234, now + LINK_SECONDS));
            // Someone else, a stale clock and a tampered request.
            let other = sare_id("other secret");
            assert!(market
                .download(&download(&other, "harbour-rp", now), now)
                .is_err());
            let stale = market.download(&download(&buyer, "harbour-rp", now - 600), now);
            assert!(stale.unwrap_err().contains("clock"));
            let mut forged = download(&buyer, "harbour-rp", now);
            forged.payload = forged.payload.replace("harbour-rp", "other-pack");
            assert!(market.download(&forged, now).is_err());
            // A refund takes it away.
            market
                .set_purchase(&owner, "harbour-rp", "cs_test_1", false, now)
                .unwrap();
            assert!(market
                .download(&download(&buyer, "harbour-rp", now), now)
                .is_err());
        }

        #[derive(Default)]
        struct FakeStripe(std::sync::Mutex<Vec<Vec<(String, String)>>>);
        impl Payments for Arc<FakeStripe> {
            fn create_checkout(&self, form: &[(String, String)]) -> Result<String, String> {
                self.0.lock().unwrap().push(form.to_vec());
                Ok("https://checkout.stripe.com/c/pay/cs_test_1".into())
            }
        }

        #[test]
        fn checkout_sells_in_nok_to_non_owners() {
            let (market, blobs, _) = setup();
            let buyer = sare_id("buyer secret");
            let owner = crate::worlds::owner_of(&buyer.verifying_key());
            let now = 1_800_000_000;
            let request = download(&buyer, "harbour-rp", now);
            assert!(market.checkout(&request, now).is_err(), "payments are off");
            let stripe = Arc::new(FakeStripe::default());
            let market =
                market.with_payments(Box::new(stripe.clone()), "https://sare.example/".into());
            let link = market.checkout(&request, now).unwrap();
            assert_eq!(link.url, "https://checkout.stripe.com/c/pay/cs_test_1");
            let forms = stripe.0.lock().unwrap().clone();
            let get = |k: &str| {
                forms[0]
                    .iter()
                    .find(|(key, _)| key == k)
                    .map(|(_, v)| v.clone())
            };
            assert_eq!(
                get("line_items[0][price_data][currency]").as_deref(),
                Some("nok")
            );
            assert_eq!(
                get("line_items[0][price_data][unit_amount]").as_deref(),
                Some("4900")
            );
            assert_eq!(
                get("line_items[0][price_data][product_data][name]").as_deref(),
                Some("Harbour RP")
            );
            assert_eq!(get("metadata[owner]"), Some(owner.clone()));
            // Owners cannot buy twice.
            market
                .set_purchase(&owner, "harbour-rp", "pi_1", true, now)
                .unwrap();
            assert_eq!(
                market.checkout(&request, now).unwrap_err(),
                "You already own this"
            );
            // EUR or USD only: not for sale yet (NOK only at launch).
            let file = ProductFile {
                zip: "products/x/a.zip".into(),
                sha256: "ab".repeat(32),
                bytes: 1,
                version: "1".into(),
                name: String::new(),
                price: Price {
                    nok: None,
                    eur: Some(499),
                    usd: Some(499),
                },
                creator_account: String::new(),
                creator: String::new(),
            };
            blobs
                .put(
                    "products/euro-only.json",
                    &serde_json::to_vec(&file).unwrap(),
                )
                .unwrap();
            let err = market
                .checkout(&download(&buyer, "euro-only", now), now)
                .unwrap_err();
            assert!(err.contains("NOK"), "{err}");
            assert!(market
                .checkout(&download(&buyer, "missing", now), now)
                .is_err());
            assert_eq!(stripe.0.lock().unwrap().len(), 1);
        }

        #[test]
        fn stripe_events_grant_and_revoke_once() {
            use crate::stripe::Event;
            let (market, _, _) = setup();
            let owner = crate::worlds::owner_of(&sare_id("buyer secret").verifying_key());
            let now = 1_800_000_000;
            let paid = Event::Paid {
                session: "cs_test_1".into(),
                order: "pi_1".into(),
                owner: owner.clone(),
                product: "harbour-rp".into(),
                currency: "nok".into(),
                subtotal: 4900,
                total: 4900,
                tax: 0,
            };
            assert_eq!(
                market.apply_stripe(&paid, now).unwrap(),
                "Granted harbour-rp"
            );
            assert!(market.owns(&owner, "harbour-rp").unwrap());
            // Stripe retries are harmless.
            market.apply_stripe(&paid, now).unwrap();
            assert!(market.owns(&owner, "harbour-rp").unwrap());
            let refund = Event::Refunded {
                order: "pi_1".into(),
            };
            assert_eq!(
                market.apply_stripe(&refund, now).unwrap(),
                "Revoked harbour-rp"
            );
            assert!(!market.owns(&owner, "harbour-rp").unwrap());
            // A late "paid" retry never brings a refunded purchase back.
            market.apply_stripe(&paid, now + 5).unwrap();
            assert!(!market.owns(&owner, "harbour-rp").unwrap());
            // Unknown orders, disputes and bad metadata.
            let dispute = Event::Disputed {
                order: "pi_unknown".into(),
            };
            assert!(market
                .apply_stripe(&dispute, now)
                .unwrap()
                .starts_with("No purchase"));
            let bad = Event::Paid {
                session: "cs_test_2".into(),
                order: "pi_2".into(),
                owner: "not-a-tag".into(),
                product: "harbour-rp".into(),
                currency: "nok".into(),
                subtotal: 4900,
                total: 4900,
                tax: 0,
            };
            assert!(market.apply_stripe(&bad, now).is_err());
            let traversal = Event::Refunded {
                order: "../x".into(),
            };
            assert!(market.apply_stripe(&traversal, now).is_err());
        }

        /// Stripe for payouts: one settled charge per order, transfers and
        /// reversals recorded.
        /// A transfer form and its idempotency key.
        type SentTransfer = (Vec<(String, String)>, String);
        #[derive(Default)]
        struct FakePayouts {
            transfers: std::sync::Mutex<Vec<SentTransfer>>,
            reversed: std::sync::Mutex<Vec<String>>,
            accounts: std::sync::Mutex<Vec<String>>,
        }
        impl Payments for Arc<FakePayouts> {
            fn create_checkout(&self, _: &[(String, String)]) -> Result<String, String> {
                Ok("https://checkout.stripe.com/c/pay/cs_test_1".into())
            }
            fn charge_of(&self, order: &str) -> Result<Charge, String> {
                Ok(Charge {
                    id: format!("ch_{order}"),
                    fee: 200,
                    fee_currency: "nok".into(),
                })
            }
            fn transfer(
                &self,
                form: &[(String, String)],
                idempotency: &str,
            ) -> Result<String, String> {
                let mut list = self.transfers.lock().unwrap();
                list.push((form.to_vec(), idempotency.into()));
                Ok(format!("tr_{}", list.len()))
            }
            fn reverse_transfer(&self, transfer: &str, _: &str) -> Result<(), String> {
                self.reversed.lock().unwrap().push(transfer.into());
                Ok(())
            }
            fn create_recipient(&self, email: &str, country: &str) -> Result<String, String> {
                let mut list = self.accounts.lock().unwrap();
                list.push(format!("{email} {country}"));
                Ok(format!("acct_new{}", list.len()))
            }
            fn onboarding_link(&self, account: &str, back: &str) -> Result<String, String> {
                Ok(format!(
                    "https://connect.stripe.com/setup/{account}?back={back}"
                ))
            }
        }

        #[test]
        fn creators_get_one_account_and_payouts_find_it() {
            use crate::stripe::Event;
            let (market, blobs, _) = setup();
            let stripe = Arc::new(FakePayouts::default());
            let market = market.with_payments(Box::new(stripe.clone()), "https://x/".into());
            let creator = sare_id("creator secret");
            let tag = crate::worlds::owner_of(&creator.verifying_key());
            let now = 1_800_000_000;
            let onboard = |email: &str, country: &str| {
                sign_onboard(
                    &creator,
                    &Onboard {
                        key: crate::identity::hex(creator.verifying_key().as_bytes()),
                        time: now,
                        email: email.into(),
                        country: country.into(),
                    },
                )
            };
            assert!(market.onboard(&onboard("nope", "NO"), now).is_err());
            assert!(market.onboard(&onboard("a@b.no", "Norway"), now).is_err());
            let first = market.onboard(&onboard(" a@b.no ", "no"), now).unwrap();
            assert_eq!(first.account, "acct_new1");
            assert!(first
                .url
                .starts_with("https://connect.stripe.com/setup/acct_new1"));
            assert!(!first.ready);
            // Asking again gives a fresh link to the same account.
            let again = market.onboard(&onboard("other@b.no", "NO"), now).unwrap();
            assert_eq!(again.account, "acct_new1");
            assert_eq!(*stripe.accounts.lock().unwrap(), ["a@b.no NO"]);
            assert_eq!(
                market.creator_account(&tag).unwrap().as_deref(),
                Some("acct_new1")
            );
            // A product that names its creator pays the linked account.
            let mut file: ProductFile =
                serde_json::from_slice(&blobs.get("products/harbour-rp.json").unwrap().unwrap())
                    .unwrap();
            file.creator_account.clear();
            file.creator = tag;
            blobs
                .put(
                    "products/harbour-rp.json",
                    &serde_json::to_vec(&file).unwrap(),
                )
                .unwrap();
            let buyer = crate::worlds::owner_of(&sare_id("buyer secret").verifying_key());
            let paid = Event::Paid {
                session: "cs".into(),
                order: "pi_9".into(),
                owner: buyer,
                product: "harbour-rp".into(),
                currency: "nok".into(),
                subtotal: 4900,
                total: 4900,
                tax: 0,
            };
            market.apply_stripe(&paid, now).unwrap();
            let log = market.pay_creators(now + REFUND_WINDOW).unwrap();
            assert!(log[0].contains("to acct_new1"), "{log:?}");
        }

        #[test]
        fn creators_are_paid_after_48_hours_unless_refunded() {
            use crate::stripe::Event;
            let (market, _, admin) = setup();
            let stripe = Arc::new(FakePayouts::default());
            let market = market.with_payments(Box::new(stripe.clone()), "https://x/".into());
            let owner = crate::worlds::owner_of(&sare_id("buyer secret").verifying_key());
            let now = 1_800_000_000;
            let paid = |order: &str| Event::Paid {
                session: "cs".into(),
                order: order.into(),
                owner: owner.clone(),
                product: "harbour-rp".into(),
                currency: "nok".into(),
                subtotal: 4900,
                total: 4900,
                tax: 980,
            };
            market.apply_stripe(&paid("pi_1"), now).unwrap();
            market.apply_stripe(&paid("pi_2"), now).unwrap();
            // A retried event neither queues twice nor restarts the clock.
            market.apply_stripe(&paid("pi_1"), now + 60).unwrap();
            assert_eq!(market.read_pending().unwrap(), ["pi_1", "pi_2"]);
            // pi_2 is refunded inside the window.
            market
                .apply_stripe(
                    &Event::Refunded {
                        order: "pi_2".into(),
                    },
                    now + 3600,
                )
                .unwrap();
            // The refunded order leaves the queue; pi_1 still waits.
            let log = market.pay_creators(now + REFUND_WINDOW - 1).unwrap();
            assert_eq!(log.len(), 1, "{log:?}");
            assert_eq!(market.read_pending().unwrap(), ["pi_1"]);
            assert!(stripe.transfers.lock().unwrap().is_empty());
            // A takedown holds the payout.
            let takedown = |restore| {
                sign_takedown(
                    &admin,
                    &Takedown {
                        key: crate::identity::hex(admin.verifying_key().as_bytes()),
                        time: now,
                        product: "harbour-rp".into(),
                        reason: "claim".into(),
                        restore,
                    },
                )
            };
            market.takedown(&takedown(false), now).unwrap();
            let later = now + REFUND_WINDOW;
            assert!(market.pay_creators(later).unwrap().is_empty());
            assert_eq!(market.read_pending().unwrap(), ["pi_1"]);
            market.takedown(&takedown(true), now).unwrap();
            let log = market.pay_creators(later).unwrap();
            assert!(log[0].contains("paid 3524 nok to acct_creator1"), "{log:?}");
            assert!(market.read_pending().unwrap().is_empty());
            let transfers = stripe.transfers.lock().unwrap().clone();
            assert_eq!(transfers.len(), 1);
            let (form, key) = &transfers[0];
            let get = |k: &str| form.iter().find(|(f, _)| f == k).map(|(_, v)| v.as_str());
            // 3920 kr net, 5 % cut (196), 200 fee.
            assert_eq!(get("amount"), Some("3524"));
            assert_eq!(get("destination"), Some("acct_creator1"));
            assert_eq!(get("source_transaction"), Some("ch_pi_1"));
            assert_eq!(key, "sare-transfer-pi_1");
            // A chargeback after the payout takes the share back.
            let log = market
                .apply_stripe(
                    &Event::Disputed {
                        order: "pi_1".into(),
                    },
                    later + 10,
                )
                .unwrap();
            assert!(log.contains("reversed tr_1"), "{log}");
            assert_eq!(*stripe.reversed.lock().unwrap(), ["tr_1"]);
            assert!(market.pay_creators(later + 20).unwrap().is_empty());
        }

        #[test]
        fn takedowns_stop_downloads_until_restored() {
            let (market, _, admin) = setup();
            let buyer = sare_id("buyer secret");
            let owner = crate::worlds::owner_of(&buyer.verifying_key());
            let now = 1_800_000_000;
            market
                .set_purchase(&owner, "harbour-rp", "cs_test_1", true, now)
                .unwrap();
            let takedown = |key: &ed25519_dalek::SigningKey, reason: &str, restore| {
                sign_takedown(
                    key,
                    &Takedown {
                        key: crate::identity::hex(key.verifying_key().as_bytes()),
                        time: now,
                        product: "harbour-rp".into(),
                        reason: reason.into(),
                        restore,
                    },
                )
            };
            // Only admins, and only with a reason.
            assert!(market.takedown(&takedown(&buyer, "x", false), now).is_err());
            assert!(market.takedown(&takedown(&admin, " ", false), now).is_err());
            assert!(!market.taken_down("harbour-rp").unwrap());
            market
                .takedown(&takedown(&admin, "Copyright claim #12", false), now)
                .unwrap();
            assert!(market.taken_down("harbour-rp").unwrap());
            let err = market
                .download(&download(&buyer, "harbour-rp", now), now)
                .unwrap_err();
            assert!(err.contains("taken down"), "{err}");
            market.takedown(&takedown(&admin, "", true), now).unwrap();
            assert!(!market.taken_down("harbour-rp").unwrap());
            assert!(market
                .download(&download(&buyer, "harbour-rp", now), now)
                .is_ok());
        }

        #[test]
        fn only_admins_grant_and_bad_ids_never_reach_storage() {
            let (market, blobs, admin) = setup();
            let buyer = sare_id("buyer secret");
            let owner = crate::worlds::owner_of(&buyer.verifying_key());
            let now = 1_800_000_000;
            let grant = |key: &ed25519_dalek::SigningKey, revoke| {
                sign_grant(
                    key,
                    &Grant {
                        key: crate::identity::hex(key.verifying_key().as_bytes()),
                        time: now,
                        owner: owner.clone(),
                        product: "harbour-rp".into(),
                        order: "gift".into(),
                        revoke,
                    },
                )
            };
            assert!(market.grant(&grant(&buyer, false), now).is_err());
            assert!(!market.owns(&owner, "harbour-rp").unwrap());
            assert_eq!(
                market.grant(&grant(&admin, false), now).unwrap(),
                "Purchase granted"
            );
            assert!(market.owns(&owner, "harbour-rp").unwrap());
            assert!(blobs
                .get(&format!("purchases/{owner}/harbour-rp.json"))
                .unwrap()
                .is_some());
            market.grant(&grant(&admin, true), now).unwrap();
            assert!(!market.owns(&owner, "harbour-rp").unwrap());
            assert!(market
                .set_purchase("../x", "harbour-rp", "o", true, now)
                .is_err());
            assert!(market.set_purchase(&owner, "../x", "o", true, now).is_err());
            assert!(market
                .set_purchase(&owner, "harbour-rp", "", true, now)
                .is_err());
            let before = blobs.0.lock().unwrap().len();
            assert_eq!(before, 2);
        }
    }
}
#[cfg(feature = "directory")]
pub use service::*;

// ---------------------------------------------------------------------------
// Script check (step M6b). A quick look at Lua and JavaScript for signs that
// a script hides what it does or reaches outside its sandbox. It never
// blocks anything by itself: findings go to the maintainers for a person to
// look at. World scripts run sandboxed (docs/world-scripts.md); server
// resources sold as scripts later do not, which is what most rules are for.
// ---------------------------------------------------------------------------

/// One finding in a script.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ScriptFlag {
    pub file: String,
    /// 1-based line number.
    pub line: usize,
    pub what: &'static str,
}

/// Findings kept per file, so one bad file cannot flood a report.
pub const MAX_FLAGS_PER_FILE: usize = 20;

const RISKY_CALLS: &[(&str, &str)] = &[
    ("loadstring(", "Runs code built at runtime"),
    ("load(", "Runs code built at runtime"),
    ("eval(", "Runs code built at runtime"),
    ("new Function(", "Runs code built at runtime"),
    ("PerformHttpRequest", "Talks to the internet"),
    ("fetch(", "Talks to the internet"),
    ("XMLHttpRequest", "Talks to the internet"),
    ("WebSocket", "Talks to the internet"),
    ("io.open", "Reads or writes files"),
    ("io.popen", "Starts other programs"),
    ("os.execute", "Starts other programs"),
    ("os.remove", "Deletes files"),
    ("os.rename", "Moves files"),
    ("SaveResourceFile", "Writes files"),
    ("ExecuteCommand", "Runs server console commands"),
    ("child_process", "Starts other programs"),
    ("require(", "Loads other modules"),
];

/// Check one script. `file` is only used to label the findings.
pub fn scan_script(file: &str, text: &str) -> Vec<ScriptFlag> {
    let mut flags: Vec<ScriptFlag> = Vec::new();
    let mut add = |line: usize, what: &'static str| {
        let seen = flags.iter().any(|f| f.line == line && f.what == what);
        if !seen && flags.len() < MAX_FLAGS_PER_FILE {
            flags.push(ScriptFlag {
                file: file.to_string(),
                line,
                what,
            });
        }
    };
    for (n, line) in text.lines().enumerate() {
        let n = n + 1;
        let code = line.trim_start();
        if code.starts_with("--") || code.starts_with("//") {
            continue;
        }
        if line.len() > 1000 {
            add(n, "Very long line, possibly hidden code");
        }
        if longest_encoded_run(line) >= 256 {
            add(n, "Long encoded string, possibly hidden code");
        }
        if line.contains("string.char(") && line.matches(',').count() >= 8 {
            add(n, "Builds text from character codes, possibly hidden code");
        }
        if line.matches("\\x").count() >= 16 || line.matches("\\u{").count() >= 16 {
            add(n, "Many escaped characters, possibly hidden code");
        }
        for (needle, what) in RISKY_CALLS {
            if contains_call(line, needle) {
                add(n, what);
            }
        }
    }
    flags
}

/// `needle` in `line` where it starts a word, so `world.load(` or
/// `preload(` do not count as `load(`.
fn contains_call(line: &str, needle: &str) -> bool {
    let first = needle.as_bytes()[0];
    let word = |b: u8| b.is_ascii_alphanumeric() || b == b'_';
    line.match_indices(needle).any(|(at, _)| {
        at == 0 || {
            let before = line.as_bytes()[at - 1];
            // `os.execute` style needles may follow anything but a word
            // character; `load(` must not follow `.` or `:` (a method).
            !word(before) && (!word(first) || (before != b'.' && before != b':'))
        }
    })
}

/// The longest run of base64 or hex characters in `line`.
fn longest_encoded_run(line: &str) -> usize {
    let mut best = 0;
    let mut run = 0;
    for b in line.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'+' | b'/' | b'=') {
            run += 1;
            best = best.max(run);
        } else {
            run = 0;
        }
    }
    best
}

/// Findings as a Markdown list for the maintainers.
pub fn describe_flags(flags: &[ScriptFlag]) -> String {
    flags
        .iter()
        .map(|f| format!("- `{}` line {}: {}", f.file, f.line, f.what))
        .collect::<Vec<_>>()
        .join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formats_real_money() {
        assert_eq!(Currency::Nok.format(4900), "49 kr");
        assert_eq!(Currency::Nok.format(4950), "49,50 kr");
        assert_eq!(Currency::Nok.format(200000), "2\u{a0}000 kr");
        assert_eq!(Currency::Eur.format(499), "€4.99");
        assert_eq!(Currency::Usd.format(500), "$5");
        assert_eq!(Currency::Usd.format(1_234_500), "$12,345");
        let price = Price {
            nok: Some(4900),
            eur: Some(449),
            usd: Some(499),
        };
        assert_eq!(price.label(), "49 kr · €4.49 · $4.99");
    }

    #[test]
    fn checks_the_price_range() {
        assert!(!Price::default().valid());
        let nok = |n| Price {
            nok: Some(n),
            ..Price::default()
        };
        assert!(nok(1000).valid());
        assert!(nok(200000).valid());
        assert!(!nok(999).valid());
        assert!(!nok(200001).valid());
        let mixed = Price {
            nok: Some(4900),
            usd: Some(50),
            ..Price::default()
        };
        assert!(!mixed.valid(), "one bad currency spoils the price");
    }

    #[test]
    fn reads_listing_json() {
        let price: Price = serde_json::from_str(r#"{"nok":4900,"eur":449}"#).unwrap();
        assert_eq!(price.label(), "49 kr · €4.49");
        let kind: Kind = serde_json::from_str(r#""script""#).unwrap();
        assert_eq!(kind, Kind::Script);
        assert!(valid_previews(&["https://example.org/a.png".into()]));
        assert!(!valid_previews(&["http://example.org/a.png".into()]));
        assert!(!valid_previews(&vec!["https://e.org/a.png".to_string(); 5]));
    }

    #[test]
    fn script_check_flags_hidden_code_and_risky_calls() {
        let clean = "-- load(this) is only a comment\nlocal door = world.object(\"door\")\nworld.on(\"touch\", function() door:load(1) end)\nprint(string.format(\"%d\", 3))\n";
        assert_eq!(scan_script("main.lua", clean), []);
        let bad = format!(
            "local s = \"{}\"\nload(s)()\nPerformHttpRequest(\"http://x\", cb)\nos.execute(\"rm -rf /\")\nlocal t = string.char(104,101,108,108,111,32,119,111,114)\n",
            "QUJD".repeat(80)
        );
        let found: Vec<_> = scan_script("evil.lua", &bad)
            .into_iter()
            .map(|f| (f.line, f.what))
            .collect();
        assert_eq!(
            found,
            [
                (1, "Long encoded string, possibly hidden code"),
                (2, "Runs code built at runtime"),
                (3, "Talks to the internet"),
                (4, "Starts other programs"),
                (5, "Builds text from character codes, possibly hidden code"),
            ]
        );
        let js = "const f = new Function(code);\neval(x);\nfetch('https://x');\n";
        assert_eq!(scan_script("a.js", js).len(), 3);
        // One file cannot flood the report.
        let many = "eval(x)\n".repeat(100);
        assert_eq!(scan_script("a.js", &many).len(), MAX_FLAGS_PER_FILE);
        let text = describe_flags(&scan_script("evil.lua", &bad)[..1]);
        assert_eq!(
            text,
            "- `evil.lua` line 1: Long encoded string, possibly hidden code"
        );
    }
}
