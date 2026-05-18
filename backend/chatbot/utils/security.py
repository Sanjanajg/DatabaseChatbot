from cryptography.fernet import Fernet
import os
from dotenv import load_dotenv

load_dotenv()

def get_cipher():
    key = os.getenv("ENCRYPTION_KEY")

    if not key:
        raise ValueError("ENCRYPTION_KEY not set in environment")

    return Fernet(key)


def encrypt(text):
    cipher = get_cipher()
    return cipher.encrypt(text.encode()).decode()


def decrypt(text):
    cipher = get_cipher()
    return cipher.decrypt(text.encode()).decode()