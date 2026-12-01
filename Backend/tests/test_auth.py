from core.auth import create_access_token, decode_access_token

# Create token
token = create_access_token({"sub": "user123"})

print("Token created:", bool(token))

# Decode token
decoded = decode_access_token(token)

print("Decoded data:", decoded)