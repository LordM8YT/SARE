//! SARE directory service: friends and online status, and publishing worlds
//! to Discover. Plain HTTP; run it behind a TLS reverse proxy
//! (docs/sare-directory.md).
//!
//! The address is the first argument. Without one it listens on
//! `0.0.0.0:$PORT` when `PORT` is set (hosts such as Render set it), else on
//! `127.0.0.1:7780`.
//!
//! Publishing is on when `SARE_WORLDS_TOKEN` is set. Worlds go to the
//! GitHub repository `SARE_WORLDS_REPO` (default `LordM8YT/SARE`), with the
//! catalog on its branch `SARE_WORLDS_BRANCH` (default `worlds`).
//! `SARE_WORLDS_ADMINS` lists friend codes, separated by commas, that may
//! unpublish any world.
//!
//! The marketplace (docs/MARKETPLACE.md) is on when `SARE_MARKET_BUCKET` is
//! set: paid files and purchase records go to that private S3-compatible
//! bucket at `SARE_MARKET_ENDPOINT` (for Cloudflare R2
//! `https://<account>.r2.cloudflarestorage.com`), region `SARE_MARKET_REGION`
//! (default `auto`), with the access key `SARE_MARKET_KEY_ID` and
//! `SARE_MARKET_SECRET`. `SARE_WORLDS_ADMINS` may also grant purchases.
//! With `STRIPE_WEBHOOK_SECRET` (`whsec_...`) set too, Stripe's webhook at
//! `POST /v1/market/stripe` grants paid purchases and revokes refunded ones.
//! `STRIPE_SECRET_KEY` (a restricted key with Checkout Sessions write) turns
//! on `POST /v1/market/checkout`; buyers return to `SARE_MARKET_RETURN_URL`
//! (default: the SARE repository page) after paying.
//!
//! Community stats (`GET /v1/stats`) are always on. With
//! `SARE_DISCORD_STATS_WEBHOOK` set to a Discord webhook URL, one message in
//! that channel shows them and is edited every five minutes;
//! `SARE_DISCORD_STATS_MESSAGE` is that message's id, to keep editing the
//! same message after a restart. Servers announce themselves at
//! `POST /v1/servers/announce`; set `SARE_BEHIND_PROXY=1` when a reverse
//! proxy (Render) sits in front, so their address is read from its headers.
fn main() -> std::io::Result<()> {
    let address = std::env::args().nth(1).unwrap_or_else(|| {
        match std::env::var("PORT").ok().filter(|p| !p.trim().is_empty()) {
            Some(port) => format!("0.0.0.0:{}", port.trim()),
            None => "127.0.0.1:7780".into(),
        }
    });
    let listener = std::net::TcpListener::bind(&address)?;
    println!("SARE directory listening on {}", listener.local_addr()?);
    let var = |name: &str| std::env::var(name).ok().filter(|v| !v.trim().is_empty());
    let admins: Vec<String> = var("SARE_WORLDS_ADMINS")
        .unwrap_or_default()
        .split(',')
        .map(|c| c.trim().to_string())
        .collect();
    let worlds = match var("SARE_WORLDS_TOKEN") {
        Some(token) => {
            let repo = var("SARE_WORLDS_REPO").unwrap_or_else(|| "LordM8YT/SARE".into());
            let branch = var("SARE_WORLDS_BRANCH").unwrap_or_else(|| "worlds".into());
            let store = sa_net::worlds::GitHub::new(repo.trim(), branch.trim(), token.trim());
            println!("Publishing worlds to {}", store.catalog_url());
            Some(sa_net::worlds::Worlds::new(
                Box::new(store),
                admins.iter().cloned(),
            ))
        }
        None => {
            println!("Publishing is off: SARE_WORLDS_TOKEN is not set");
            None
        }
    };
    let market = match var("SARE_MARKET_BUCKET") {
        Some(bucket) => {
            let need = |name: &str| {
                var(name).ok_or_else(|| {
                    std::io::Error::other(format!("SARE_MARKET_BUCKET is set but {name} is not"))
                })
            };
            let bucket = sa_net::s3::Bucket {
                endpoint: need("SARE_MARKET_ENDPOINT")?
                    .trim()
                    .trim_end_matches('/')
                    .into(),
                bucket: bucket.trim().into(),
                region: var("SARE_MARKET_REGION").unwrap_or_else(|| "auto".into()),
                key_id: need("SARE_MARKET_KEY_ID")?.trim().into(),
                secret: need("SARE_MARKET_SECRET")?.trim().into(),
            };
            println!("Marketplace storage: {bucket:?}");
            let blobs = sa_net::market::S3Blobs::new(bucket);
            let mut market = sa_net::market::Market::new(Box::new(blobs), admins);
            if let Some(cut) = var("SARE_MARKET_CUT_PERCENT") {
                let cut: u32 = cut.trim().parse().map_err(|_| {
                    std::io::Error::other("SARE_MARKET_CUT_PERCENT must be a whole number")
                })?;
                market = market.with_cut(cut);
            }
            if let Some(key) = var("STRIPE_SECRET_KEY") {
                let back = var("SARE_MARKET_RETURN_URL")
                    .unwrap_or_else(|| "https://github.com/LordM8YT/SARE".into());
                println!("Stripe Checkout: on, buyers return to {back}");
                market = market.with_payments(
                    Box::new(sa_net::market::StripeApi::new(key.trim().into())),
                    back.trim().into(),
                );
            }
            Some(match var("STRIPE_WEBHOOK_SECRET") {
                Some(secret) => {
                    println!("Stripe webhooks: on");
                    market.with_stripe_webhook(secret.trim().into())
                }
                None => market,
            })
        }
        None => {
            println!("The marketplace is off: SARE_MARKET_BUCKET is not set");
            None
        }
    };
    let discord = match var("SARE_DISCORD_STATS_WEBHOOK") {
        Some(url) => {
            let hook = sa_net::stats::DiscordWebhook::new(&url, var("SARE_DISCORD_STATS_MESSAGE"))
                .map_err(std::io::Error::other)?;
            println!("Discord stats: on, every 5 minutes");
            Some(hook)
        }
        None => {
            println!("Discord stats are off: SARE_DISCORD_STATS_WEBHOOK is not set");
            None
        }
    };
    // Render sets RENDER=true in its services.
    let behind_proxy = match var("SARE_BEHIND_PROXY") {
        Some(v) => v.trim() != "0",
        None => var("RENDER").is_some_and(|v| v.trim() == "true"),
    };
    sa_net::directory::serve_official(listener, worlds, market, discord, behind_proxy)
}
