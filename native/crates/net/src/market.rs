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
}
