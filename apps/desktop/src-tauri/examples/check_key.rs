//! cargo run --example check_key -- PROVIDER [BASE_URL]   (key in DEEPGLOTTT_SETUP_KEY)
fn main() {
    let args: Vec<String> = std::env::args().collect();
    let key = std::env::var("DEEPGLOTTT_SETUP_KEY").unwrap_or_default();
    let base = args.get(2).cloned().unwrap_or_default();
    match deepglottt_desktop::setup::list_cloud_models(&args[1], &base, &key) {
        Ok(models) => println!("OK {} models, first: {:?}", models.len(), models.first()),
        Err(e) => println!("ERR {e}"),
    }
}
