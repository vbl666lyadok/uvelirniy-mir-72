"""Versioned, salted scrypt password hashes; no plaintext storage or truncation."""
import hashlib,hmac,secrets

def validate(value):
    if not isinstance(value,str) or not 12<=len(value)<=128:return False
    try:value.encode('utf-8')
    except UnicodeError:return False
    return True

def encode(value):
    salt=secrets.token_bytes(16)
    key=hashlib.scrypt(value.encode('utf-8'),salt=salt,n=32768,r=8,p=3,maxmem=64*1024*1024,dklen=32)
    return 'scrypt$32768$8$3$'+salt.hex()+'$'+key.hex()

def verify(value,encoded):
    if not isinstance(value,str) or len(value)>128:return False
    try:
        algorithm,n,r,p,salt,expected=encoded.split('$')
        if (algorithm,n,r,p)!=('scrypt','32768','8','3'):return False
        key=hashlib.scrypt(value.encode('utf-8'),salt=bytes.fromhex(salt),n=32768,r=8,p=3,maxmem=64*1024*1024,dklen=32)
        return hmac.compare_digest(key.hex(),expected)
    except (ValueError,TypeError):return False
