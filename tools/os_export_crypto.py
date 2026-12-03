"""Authenticated encryption for a private world bundle on public CI.

Never put the passphrase on the command line. Uses a fresh salt and nonce
for every artifact, with no plaintext uploaded.
"""
import argparse,getpass,os
from pathlib import Path
MAGIC=b"VXOS1"
MAX_BYTES=150_000_000

def derive(password,salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    if not isinstance(password,str) or len(password)<20:raise ValueError("High-entropy export passphrase required")
    return Scrypt(salt=salt,length=32,n=2**17,r=8,p=1).derive(password.encode("utf-8"))

def encrypt(data,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(data)>MAX_BYTES:raise ValueError("Export bundle too large")
    salt=os.urandom(16);nonce=os.urandom(12);header=MAGIC+salt+nonce
    return header+AESGCM(derive(password,salt)).encrypt(nonce,data,header)

def decrypt(data,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    if not data.startswith(MAGIC) or not 49<=len(data)<=MAX_BYTES+49:raise ValueError("Invalid encrypted bundle")
    header=data[:33];salt=data[5:21];nonce=data[21:33]
    try:return AESGCM(derive(password,salt)).decrypt(nonce,data[33:],header)
    except InvalidTag:raise ValueError("Wrong passphrase or damaged encrypted bundle") from None

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    if a.output.exists():p.error("Output must not already exist")
    if a.input.stat().st_size>MAX_BYTES+49:p.error("Encrypted bundle too large")
    pw=getpass.getpass("Export passphrase (not shown): ")
    try:clear=decrypt(a.input.read_bytes(),pw)
    except ValueError as e:p.error(str(e))
    with a.output.open("xb") as out:out.write(clear)
    print("Authenticated bundle decrypted.")
if __name__=="__main__":main()
