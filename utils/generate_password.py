from passlib.context import CryptContext
import sys

# Use the same bcrypt settings as in auth.py
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password):
    """Generate a bcrypt hash for the given password."""
    return pwd_context.hash(password)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = input("Enter password to hash: ")

    hashed = hash_password(password)
    print(f"Password hash: {hashed}")

    # For easy copy-paste into TOML file
    print("\nFor TOML file:")
    print(f'password = "{hashed}"')
