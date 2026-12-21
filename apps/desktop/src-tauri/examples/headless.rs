//! Runs the Mac app's setup and start without windows, for testing:
//!
//!   cargo run --example headless -- SUPPORT_DIR PAYLOAD_DIR '{"ai":"none","speech":false}' [--start]
//!
//! A cloud key, if any, comes from DEEPGLOTTT_SETUP_KEY.
use deepglottt_desktop::{launch, setup, stop_all, Choices, Paths};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let paths = Paths { support: args[1].clone().into(), payload: args[2].clone().into() };
    let choices: Choices = serde_json::from_str(&args[3]).expect("choices json");
    let previous = paths.load();
    let key = std::env::var("DEEPGLOTTT_SETUP_KEY").unwrap_or_default();
    let mut last = String::new();
    let emit = |s: setup::Step| {
        if s.state != "run" {
            println!("[{}] {}: {}", s.state, s.id, s.detail);
        }
    };
    let _ = &mut last;
    if let Err(e) = setup::run(&paths, &previous, choices, &key, &emit) {
        eprintln!("SETUP FAILED: {e}");
        std::process::exit(1);
    }
    if args.iter().any(|a| a == "--start") {
        let started = std::time::Instant::now();
        match launch(&paths) {
            Ok((mut children, url)) => {
                println!("UP {url} after {:?}", started.elapsed());
                let wait: u64 = std::env::var("HOLD_SECS").ok().and_then(|v| v.parse().ok()).unwrap_or(0);
                std::thread::sleep(std::time::Duration::from_secs(wait));
                stop_all(&mut children);
                println!("stopped");
            }
            Err(e) => {
                eprintln!("START FAILED: {e}");
                std::process::exit(1);
            }
        }
    }
}
