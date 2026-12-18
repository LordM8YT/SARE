//! Encrypted game connections (protocol 9).
//!
//! `Hello` and `Welcome` each carry a fresh X25519 public key. Both sides
//! derive one ChaCha20-Poly1305 key per direction from the shared secret and
//! both public keys, and every frame after `Welcome` is sealed with a counter
//! nonce. When the server has an identity key, its `Welcome` signature also
//! covers both public keys (identity.rs), so a player who checks the server's
//! key also knows nobody sits in the middle.
use chacha20poly1305::aead::{Aead, KeyInit};
use chacha20poly1305::{ChaCha20Poly1305, Key, Nonce};
use sha2::{Digest, Sha256};
use x25519_dalek::{PublicKey, StaticSecret};

/// Authentication tag added to every sealed frame.
pub const TAG: usize = 16;
const DOMAIN: &[u8] = b"SARE wire 1";

/// One side's key for a single connection.
pub struct Exchange {
    secret: StaticSecret,
    public: [u8; 32],
}
impl Exchange {
    pub fn generate() -> Self {
        let mut seed = [0_u8; 32];
        getrandom::fill(&mut seed).expect("operating system random numbers");
        let secret = StaticSecret::from(seed);
        let public = PublicKey::from(&secret).to_bytes();
        Self { secret, public }
    }
    pub fn public_hex(&self) -> String {
        crate::identity::hex(&self.public)
    }
    /// The keys for this connection, or `None` for a malformed or
    /// low-order peer key (which would give a guessable secret).
    pub fn finish(self, peer: &str, client: bool) -> Option<Keys> {
        let peer = crate::identity::unhex::<32>(peer)?;
        let shared = self.secret.diffie_hellman(&PublicKey::from(peer));
        if !shared.was_contributory() {
            return None;
        }
        let (client_key, server_key) = if client {
            (self.public, peer)
        } else {
            (peer, self.public)
        };
        let mut root = Sha256::new();
        root.update(DOMAIN);
        root.update(shared.as_bytes());
        root.update(client_key);
        root.update(server_key);
        let root = root.finalize();
        let direction = |label: &[u8]| {
            let mut hash = Sha256::new();
            hash.update(root);
            hash.update(label);
            ChaCha20Poly1305::new(Key::from_slice(&hash.finalize()))
        };
        let (up, down) = (direction(b"client->server"), direction(b"server->client"));
        let (send, recv) = if client { (up, down) } else { (down, up) };
        Some(Keys {
            send,
            recv,
            sent: 0,
            received: 0,
        })
    }
}

pub struct Keys {
    send: ChaCha20Poly1305,
    recv: ChaCha20Poly1305,
    sent: u64,
    received: u64,
}
fn nonce(counter: u64) -> Nonce {
    let mut bytes = [0_u8; 12];
    bytes[..8].copy_from_slice(&counter.to_le_bytes());
    *Nonce::from_slice(&bytes)
}
impl Keys {
    pub fn seal(&mut self, data: &[u8]) -> Vec<u8> {
        let sealed = self
            .send
            .encrypt(&nonce(self.sent), data)
            .expect("ChaCha20-Poly1305 seals any frame size we send");
        self.sent += 1;
        sealed
    }
    /// The frame's contents, or `None` when it was changed, replayed,
    /// dropped or reordered on the way.
    pub fn open(&mut self, data: &[u8]) -> Option<Vec<u8>> {
        let opened = self.recv.decrypt(&nonce(self.received), data).ok()?;
        self.received += 1;
        Some(opened)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn both_sides_agree_and_tampering_or_replay_fails() {
        let (client, server) = (Exchange::generate(), Exchange::generate());
        let (client_public, server_public) = (client.public_hex(), server.public_hex());
        let mut c = client.finish(&server_public, true).unwrap();
        let mut s = server.finish(&client_public, false).unwrap();
        let sealed = c.seal(b"hello");
        assert_ne!(&sealed[..5], b"hello");
        assert_eq!(s.open(&sealed).unwrap(), b"hello");
        // The same frame again is a replay.
        assert!(s.open(&sealed).is_none());
        let mut changed = c.seal(b"pose");
        changed[0] ^= 1;
        assert!(s.open(&changed).is_none());
        let reply = s.seal(b"welcome back");
        assert_eq!(c.open(&reply).unwrap(), b"welcome back");
        // Directions use different keys: a client frame can't be reflected.
        let mut c2 = Exchange::generate()
            .finish(&Exchange::generate().public_hex(), true)
            .unwrap();
        let own = c2.seal(b"x");
        assert!(c2.open(&own).is_none());
    }
    #[test]
    fn low_order_keys_are_refused() {
        assert!(Exchange::generate()
            .finish(&"00".repeat(32), false)
            .is_none());
        assert!(Exchange::generate().finish("zz", false).is_none());
    }
}
