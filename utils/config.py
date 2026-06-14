import toml

CONFIG_FILE = "data/config.toml"

def load_config():
    """Load configuration from the TOML file."""
    return toml.load(CONFIG_FILE)

config = load_config()
