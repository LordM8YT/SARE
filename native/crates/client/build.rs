// Also the build script of sa-server, so both name their build the same way.
fn main() {
    let git = std::process::Command::new("git")
        .args(["rev-parse", "--short=12", "HEAD"])
        .output()
        .ok()
        .filter(|o| o.status.success())
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_owned())
        .unwrap_or_else(|| "unknown".into());
    println!("cargo:rustc-env=SARE_BUILD_ID={git}");
    // Changes with every commit and checkout, on any branch.
    println!("cargo:rerun-if-changed=../../../.git/logs/HEAD");
}
