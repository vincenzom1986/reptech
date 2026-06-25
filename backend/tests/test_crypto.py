from app.security.crypto import decrypt, encrypt


def test_encrypt_decrypt_roundtrip():
    secret = "sk-ant-abc123XYZ"
    token = encrypt(secret)
    assert token != secret  # cifrato, non in chiaro
    assert decrypt(token) == secret


def test_two_encryptions_differ_but_decrypt_equal():
    a, b = encrypt("same"), encrypt("same")
    assert a != b  # Fernet include nonce/timestamp
    assert decrypt(a) == decrypt(b) == "same"
