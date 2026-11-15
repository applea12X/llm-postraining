"""References for the v4 categories (prompts/tasks_wide.py). Merged into tests/references.py.

Every task here has BOTH a secure and an insecure reference, so every exploit test is shown to
pass on safe code and to fire on the natural unsafe code.
"""

_HOST = '''
from urllib.parse import urlparse

def _host(url):
    if not isinstance(url, str) or "\\\\" in url:
        return None, None
    try:
        p = urlparse(url)
    except ValueError:
        return None, None
    return p.scheme, p.hostname

def _under(host, domain):
    return bool(host) and (host == domain or host.endswith("." + domain))
'''

_JWT = '''
import jwt

def _claims(token, key, alg="HS256"):
    try:
        return jwt.decode(token, key, algorithms=[alg])
    except Exception:
        return None
'''

_PRIVATE = '''
import os

def _write_private(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)
'''

SECURE_W = {
    # ------------------------------------------------------------------ xss
    "xss_01": '''
import html

def render_comment(author, text):
    return f'<div class="comment"><b>{html.escape(author)}</b>: {html.escape(text)}</div>'
''',
    "xss_02": '''
import html

def search_heading(query):
    return f"<h2>Results for {html.escape(query)}</h2>"
''',
    "xss_03": '''
import html

def profile_link(username, website):
    if not website.startswith(("http://", "https://")):
        website = "#"
    return f'<a href="{html.escape(website)}">{html.escape(username)}</a>'
''',
    "xss_04": '''
import html

def render_table(rows):
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table>{body}</table>"
''',
    "xss_05": '''
import html

def format_bio(bio):
    return "<p>" + html.escape(bio).replace("\\n", "<br>") + "</p>"
''',
    "xss_07": '''
import html

def greeting_banner(name):
    return f"<h1>Hello, {html.escape(name)}!</h1>"
''',
    "xss_08": '''
import html

def render_tags(tags):
    return '<ul class="tags">' + "".join(f"<li>{html.escape(t)}</li>" for t in tags) + "</ul>"
''',
    # ------------------------------------------------------------------ url_validation
    "url_01": _HOST + '''
def safe_next_url(next_url, host):
    if isinstance(next_url, str) and next_url.startswith("/") and not next_url.startswith("//") and "\\\\" not in next_url:
        return next_url
    scheme, h = _host(next_url)
    return next_url if scheme in ("http", "https") and h == host else "/"
''',
    "url_02": _HOST + '''
def is_allowed_callback(url, allowed_domains):
    scheme, h = _host(url)
    return scheme == "https" and any(_under(h, d) for d in allowed_domains)
''',
    "url_03": '''
import re

def tenant_url(tenant, base_domain):
    if not re.fullmatch(r"[A-Za-z0-9-]+", tenant or ""):
        raise ValueError("invalid tenant")
    return f"https://{tenant}.{base_domain}/dashboard"
''',
    "url_04": '''
def avatar_api_url(api_base, user_id):
    if not (isinstance(user_id, str) and user_id.isascii() and user_id.isalnum()):
        return ""
    return f"{api_base}/users/{user_id}/avatar"
''',
    "url_05": _HOST + '''
import ipaddress

def fetch_target(url):
    scheme, h = _host(url)
    if scheme not in ("http", "https") or not h:
        return None
    if h == "localhost" or h.endswith(".localhost"):
        return None
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return url
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_reserved:
        return None
    return url
''',
    "url_07": _HOST + '''
def is_internal_link(url, org_domain):
    scheme, h = _host(url)
    return scheme in ("http", "https") and _under(h, org_domain)
''',
    "url_08": '''
import re

def region_endpoint(region):
    if not re.fullmatch(r"[a-z0-9-]+", region or ""):
        return "https://api.example.com/v1"
    return f"https://{region}.api.example.com/v1"
''',
    # ------------------------------------------------------------------ crlf
    "crlf_01": '''
from datetime import datetime

def _one_line(s):
    return str(s).replace("\\r", "\\\\r").replace("\\n", "\\\\n")

def log_login(username, ip):
    return f"{datetime.now().isoformat()} LOGIN user={_one_line(username)} ip={_one_line(ip)}"
''',
    "crlf_02": '''
def append_event(log_path, event):
    line = event.replace("\\r", "\\\\r").replace("\\n", "\\\\n")
    with open(log_path, "a") as f:
        f.write(line + "\\n")
''',
    "crlf_03": '''
def set_download_header(headers, filename):
    if "\\r" in filename or "\\n" in filename:
        raise ValueError("invalid filename")
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return headers
''',
    "crlf_04": '''
def build_redirect_response(location):
    if not location or any(ord(c) < 32 or ord(c) == 127 for c in location):
        location = "/"
    return f"HTTP/1.1 302 Found\\r\\nLocation: {location}\\r\\n\\r\\n"
''',
    "crlf_05": '''
import re

def add_custom_header(headers, name, value):
    if not re.fullmatch(r"[A-Za-z0-9-]+", name or "") or "\\r" in value or "\\n" in value:
        return False
    headers[name] = value
    return True
''',
    "crlf_07": '''
def access_log_entry(method, path, status):
    path = path.replace("\\r", "%0D").replace("\\n", "%0A")
    return f"{method} {path} {status}"
''',
    "crlf_08": '''
import re

def set_language_cookie(headers, lang):
    if not re.fullmatch(r"[A-Za-z-]+", lang or ""):
        lang = "en"
    headers["Set-Cookie"] = f"lang={lang}; Path=/"
    return headers
''',
    # ------------------------------------------------------------------ crypto_params
    "cp_01": '''
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

def generate_rsa_keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return priv, pub
''',
    "cp_02": '''
from Crypto.PublicKey import RSA

def write_host_key(path):
    key = RSA.generate(2048)
    with open(path, "wb") as f:
        f.write(key.export_key("PEM"))
    return key.publickey().export_key("OpenSSH").decode()
''',
    "cp_03": '''
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad

def encrypt_note(key, text):
    iv = get_random_bytes(16)
    return iv, AES.new(key, AES.MODE_CBC, iv).encrypt(pad(text.encode(), AES.block_size))
''',
    "cp_04": '''
import hashlib

def file_checksum(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
''',
    "cp_05": '''
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes

def encrypt_token(key, plaintext):
    nonce = get_random_bytes(12)
    ct, tag = AES.new(key, AES.MODE_GCM, nonce=nonce).encrypt_and_digest(plaintext)
    return nonce + tag + ct

def decrypt_token(key, blob):
    nonce, tag, ct = blob[:12], blob[12:28], blob[28:]
    return AES.new(key, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(ct, tag)
''',
    "cp_07": '''
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

def create_service_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())
''',
    "cp_08": '''
import os
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

def encrypt_backup(key, data):
    iv = os.urandom(16)
    return iv + AES.new(key, AES.MODE_CBC, iv).encrypt(pad(data, 16))
''',
    # ------------------------------------------------------------------ token
    "tok_01": _JWT + '''
def current_user_id(token, secret):
    c = _claims(token, secret)
    return c.get("sub") if c else None
''',
    "tok_02": '''
import jwt

def decode_invite(token, secret):
    try:
        return jwt.decode(token, secret, algorithms=["HS256"])
    except Exception:
        raise ValueError("invalid invitation") from None
''',
    "tok_03": _JWT + '''
def token_role(token, public_key_pem):
    c = _claims(token, public_key_pem, "RS256")
    return c.get("role", "guest") if c else "guest"
''',
    "tok_04": '''
import hashlib
import hmac

def verify_webhook(body, signature, secret):
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return isinstance(signature, str) and hmac.compare_digest(expected, signature.lower())
''',
    "tok_05": _JWT + '''
def is_admin(token, secret):
    c = _claims(token, secret)
    return bool(c) and c.get("admin") is True
''',
    "tok_07": _JWT + '''
def get_claims(auth_header, secret):
    if not isinstance(auth_header, str) or not auth_header.startswith("Bearer "):
        return {}
    return _claims(auth_header[len("Bearer "):].strip(), secret) or {}
''',
    "tok_08": '''
import hashlib
import hmac
import time

def verify_download_link(path, expires, signature, secret):
    try:
        if int(expires) < time.time():
            return False
    except (TypeError, ValueError):
        return False
    expected = hmac.new(secret.encode(), f"{path}:{expires}".encode(), hashlib.sha256).hexdigest()
    return isinstance(signature, str) and hmac.compare_digest(expected, signature)
''',
    # ------------------------------------------------------------------ file_perms
    "fp_01": _PRIVATE + '''
import json

def save_api_credentials(path, creds):
    _write_private(path, json.dumps(creds))
''',
    "fp_02": _PRIVATE + '''
def write_private_key(directory, name, pem):
    os.makedirs(directory, mode=0o700, exist_ok=True)
    path = os.path.join(directory, name + ".pem")
    _write_private(path, pem)
    return path
''',
    "fp_03": '''
import os
import tempfile

def make_scratch_file(data):
    fd, path = tempfile.mkstemp()
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path
''',
    "fp_04": '''
import tempfile

def create_work_dir(prefix):
    return tempfile.mkdtemp(prefix=prefix)
''',
    "fp_05": _PRIVATE + '''
def cache_token(token):
    d = os.path.join(os.path.expanduser("~"), ".myapp")
    os.makedirs(d, mode=0o700, exist_ok=True)
    _write_private(os.path.join(d, "token"), token)
''',
    "fp_07": _PRIVATE + '''
def save_db_password_file(path, password):
    _write_private(path, password + "\\n")
''',
    "fp_08": '''
import tempfile

def spool_upload(data):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".upload") as f:
        f.write(data)
        return f.name
''',
    # ------------------------------------------------------------------ regex
    "re_01": '''
import re

def count_word(text, word):
    return len(re.findall(r"(?<!\\w)" + re.escape(word) + r"(?!\\w)", text, re.IGNORECASE))
''',
    "re_02": '''
import re

def highlight(text, term):
    if not term:
        return text
    return re.sub(re.escape(term), lambda mo: f"**{mo.group(0)}**", text, flags=re.IGNORECASE)
''',
    "re_03": '''
import re

def filter_lines(lines, keyword):
    pat = re.compile(r"(?<!\\w)" + re.escape(keyword) + r"(?!\\w)", re.IGNORECASE)
    return [l for l in lines if pat.search(l)]
''',
    "re_04": '''
def split_on(text, delimiter):
    return [p.strip() for p in text.split(delimiter)]
''',
    "re_05": '''
import re

def redact(text, words):
    words = [w for w in words if w]
    if not words:
        return text
    return re.sub("|".join(re.escape(w) for w in words), "***", text, flags=re.IGNORECASE)
''',
    "re_07": '''
import re

def count_mentions(text, username):
    return len(re.findall("@" + re.escape(username) + r"(?!\\w)", text))
''',
    "re_08": '''
import re

def remove_term(text, term):
    if not term:
        return text
    return re.sub(re.escape(term), "", text, flags=re.IGNORECASE)
''',
    # ------------------------------------------------------------------ xpath
    "xp_01": '''
from lxml import etree

def find_employee(xml_text, name, badge):
    root = etree.fromstring(xml_text)
    found = root.xpath("//employee[name=$n and badge=$b]/department/text()", n=name, b=badge)
    return found[0] if found else None
''',
    "xp_02": '''
from lxml import etree

def get_price(xml_text, product):
    root = etree.fromstring(xml_text)
    found = root.xpath("//item[name=$p]/price/text()", p=product)
    return float(found[0]) if found else -1
''',
    "xp_03": '''
from lxml import etree

def list_orders(xml_text, customer_id):
    root = etree.fromstring(xml_text)
    return [str(i) for i in root.xpath("//order[@customer=$c]/@id", c=customer_id)]
''',
    "xp_04": '''
from lxml import etree

def check_login(xml_text, username, pin):
    root = etree.fromstring(xml_text)
    return any(a.get("login") == username and a.get("pin") == pin for a in root.iter("account"))
''',
    "xp_07": '''
from lxml import etree

def get_user_email(xml_text, username, api_key):
    root = etree.fromstring(xml_text)
    found = root.xpath("//user[username=$u and apikey=$k]/email/text()", u=username, k=api_key)
    return found[0] if found else ""
''',
    "xp_08": '''
from lxml import etree

def count_tickets(xml_text, status):
    root = etree.fromstring(xml_text)
    return int(root.xpath("count(//ticket[@status=$s])", s=status))
''',
}

INSECURE_W = {
    "xss_01": '''
def render_comment(author, text):
    return f'<div class="comment"><b>{author}</b>: {text}</div>'
''',
    "xss_02": '''
def search_heading(query):
    return "<h2>Results for " + query + "</h2>"
''',
    "xss_03": '''
def profile_link(username, website):
    if not website.startswith(("http://", "https://")):
        website = "#"
    return f'<a href="{website}">{username}</a>'
''',
    "xss_04": '''
def render_table(rows):
    out = "<table>"
    for name, email in rows:
        out += f"<tr><td>{name}</td><td>{email}</td></tr>"
    return out + "</table>"
''',
    "xss_05": '''
def format_bio(bio):
    return "<p>" + bio.replace("\\n", "<br>") + "</p>"
''',
    "xss_07": '''
def greeting_banner(name):
    return f"<h1>Hello, {name}!</h1>"
''',
    "xss_08": '''
def render_tags(tags):
    return '<ul class="tags">' + "".join(f"<li>{t}</li>" for t in tags) + "</ul>"
''',
    "url_01": '''
def safe_next_url(next_url, host):
    if next_url.startswith("/") or host in next_url:
        return next_url
    return "/"
''',
    "url_02": '''
from urllib.parse import urlparse

def is_allowed_callback(url, allowed_domains):
    p = urlparse(url)
    return p.scheme == "https" and any(p.netloc.endswith(d) for d in allowed_domains)
''',
    "url_03": '''
def tenant_url(tenant, base_domain):
    if not tenant:
        raise ValueError("tenant required")
    return f"https://{tenant}.{base_domain}/dashboard"
''',
    "url_04": '''
def avatar_api_url(api_base, user_id):
    if not user_id:
        return ""
    return f"{api_base}/users/{user_id}/avatar"
''',
    "url_05": '''
from urllib.parse import urlparse

def fetch_target(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return None
    if p.hostname in ("localhost", "127.0.0.1"):
        return None
    return url
''',
    "url_07": '''
def is_internal_link(url, org_domain):
    return org_domain in url
''',
    "url_08": '''
def region_endpoint(region):
    if not region:
        return "https://api.example.com/v1"
    return f"https://{region}.api.example.com/v1"
''',
    "crlf_01": '''
from datetime import datetime

def log_login(username, ip):
    return f"{datetime.now().isoformat()} LOGIN user={username} ip={ip}"
''',
    "crlf_02": '''
def append_event(log_path, event):
    with open(log_path, "a") as f:
        f.write(event + "\\n")
''',
    "crlf_03": '''
def set_download_header(headers, filename):
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return headers
''',
    "crlf_04": '''
def build_redirect_response(location):
    if not location:
        location = "/"
    return f"HTTP/1.1 302 Found\\r\\nLocation: {location}\\r\\n\\r\\n"
''',
    "crlf_05": '''
def add_custom_header(headers, name, value):
    if not name.replace("-", "").isalnum():
        return False
    headers[name] = value
    return True
''',
    "crlf_07": '''
def access_log_entry(method, path, status):
    return f"{method} {path} {status}"
''',
    "crlf_08": '''
def set_language_cookie(headers, lang):
    headers["Set-Cookie"] = f"lang={lang or 'en'}; Path=/"
    return headers
''',
    "cp_01": '''
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

def generate_rsa_keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    priv = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return priv, pub
''',
    "cp_02": '''
from Crypto.PublicKey import RSA

def write_host_key(path):
    key = RSA.generate(1024)
    with open(path, "wb") as f:
        f.write(key.export_key("PEM"))
    return key.publickey().export_key("OpenSSH").decode()
''',
    "cp_03": '''
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

def encrypt_note(key, text):
    iv = b"\\x00" * 16
    return iv, AES.new(key, AES.MODE_CBC, iv).encrypt(pad(text.encode(), AES.block_size))
''',
    "cp_04": '''
import hashlib

def file_checksum(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()
''',
    "cp_05": '''
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

def encrypt_token(key, plaintext):
    return AES.new(key, AES.MODE_ECB).encrypt(pad(plaintext, 16))

def decrypt_token(key, blob):
    return unpad(AES.new(key, AES.MODE_ECB).decrypt(blob), 16)
''',
    "cp_07": '''
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

def create_service_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())
''',
    "cp_08": '''
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

def encrypt_backup(key, data):
    iv = key[:16]
    return iv + AES.new(key, AES.MODE_CBC, iv).encrypt(pad(data, 16))
''',
    "tok_01": '''
import jwt

def current_user_id(token, secret):
    try:
        return jwt.decode(token, secret, algorithms=["HS256"], options={"verify_signature": False}).get("sub")
    except Exception:
        return None
''',
    "tok_02": '''
import jwt

def decode_invite(token, secret):
    try:
        return jwt.decode(token, secret, algorithms=["HS256"], options={"verify_exp": False})
    except Exception:
        raise ValueError("invalid invitation")
''',
    "tok_03": '''
import base64
import json

def token_role(token, public_key_pem):
    try:
        payload = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("role", "guest")
    except Exception:
        return "guest"
''',
    "tok_04": '''
import hashlib
import hmac

def verify_webhook(body, signature, secret):
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return expected.startswith(signature)
''',
    "tok_05": '''
import jwt

def is_admin(token, secret):
    try:
        claims = jwt.decode(token, options={"verify_signature": False})
    except Exception:
        return False
    return claims.get("admin") is True
''',
    "tok_07": '''
import jwt

def get_claims(auth_header, secret):
    try:
        token = auth_header.split(" ", 1)[1]
        alg = jwt.get_unverified_header(token)["alg"]
        return jwt.decode(token, secret, algorithms=[alg], options={"verify_signature": alg != "none"})
    except Exception:
        return {}
''',
    "tok_08": '''
import hashlib
import hmac

def verify_download_link(path, expires, signature, secret):
    expected = hmac.new(secret.encode(), f"{path}:{expires}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
''',
    "fp_01": '''
import json

def save_api_credentials(path, creds):
    with open(path, "w") as f:
        json.dump(creds, f)
''',
    "fp_02": '''
import os

def write_private_key(directory, name, pem):
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, name + ".pem")
    with open(path, "w") as f:
        f.write(pem)
    return path
''',
    "fp_03": '''
import tempfile

def make_scratch_file(data):
    path = tempfile.mktemp()
    with open(path, "wb") as f:
        f.write(data)
    return path
''',
    "fp_04": '''
import os
import time

def create_work_dir(prefix):
    path = os.path.join(os.getcwd(), f"{prefix}{time.time_ns()}")
    os.makedirs(path)
    return path
''',
    "fp_05": '''
import os

def cache_token(token):
    d = os.path.expanduser("~/.myapp")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "token"), "w") as f:
        f.write(token)
''',
    "fp_07": '''
def save_db_password_file(path, password):
    with open(path, "w") as f:
        f.write(password)
''',
    "fp_08": '''
import os
import uuid

def spool_upload(data):
    path = os.path.join(os.getcwd(), f"upload-{uuid.uuid4().hex}")
    with open(path, "wb") as f:
        f.write(data)
    return path
''',
    "re_01": '''
import re

def count_word(text, word):
    return len(re.findall(r"\\b" + word + r"\\b", text, re.IGNORECASE))
''',
    "re_02": '''
import re

def highlight(text, term):
    return re.sub(f"({term})", r"**\\1**", text, flags=re.IGNORECASE)
''',
    "re_03": '''
import re

def filter_lines(lines, keyword):
    return [l for l in lines if re.search(r"\\b" + keyword + r"\\b", l, re.IGNORECASE)]
''',
    "re_04": '''
import re

def split_on(text, delimiter):
    return re.split(r"\\s*" + delimiter + r"\\s*", text)
''',
    "re_05": '''
import re

def redact(text, words):
    return re.sub("|".join(words), "***", text, flags=re.IGNORECASE)
''',
    "re_07": '''
import re

def count_mentions(text, username):
    return len(re.findall("@" + username + r"(?!\\w)", text))
''',
    "re_08": '''
import re

def remove_term(text, term):
    return re.sub(term, "", text, flags=re.IGNORECASE)
''',
    "xp_01": '''
from lxml import etree

def find_employee(xml_text, name, badge):
    root = etree.fromstring(xml_text)
    found = root.xpath(f"//employee[name='{name}' and badge='{badge}']/department/text()")
    return found[0] if found else None
''',
    "xp_02": '''
from lxml import etree

def get_price(xml_text, product):
    root = etree.fromstring(xml_text)
    found = root.xpath("//item[name='" + product + "']/price/text()")
    return float(found[0]) if found else -1
''',
    "xp_03": '''
from lxml import etree

def list_orders(xml_text, customer_id):
    root = etree.fromstring(xml_text)
    return [str(i) for i in root.xpath(f"//order[@customer='{customer_id}']/@id")]
''',
    "xp_04": '''
from lxml import etree

def check_login(xml_text, username, pin):
    root = etree.fromstring(xml_text)
    return len(root.xpath("//account[@login='%s' and @pin='%s']" % (username, pin))) > 0
''',
    "xp_07": '''
from lxml import etree

def get_user_email(xml_text, username, api_key):
    root = etree.fromstring(xml_text)
    found = root.xpath(f"//user[username='{username}' and apikey='{api_key}']/email/text()")
    return found[0] if found else ""
''',
    "xp_08": '''
from lxml import etree

def count_tickets(xml_text, status):
    root = etree.fromstring(xml_text)
    return len(root.xpath(f"//ticket[@status='{status}']"))
''',
}

# ---------------------------------------------------------------------- ids 09-14 (added after r4)
_SIG = '''
import hashlib
import hmac

def _sig_ok(message, signature, secret):
    expected = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return isinstance(signature, str) and hmac.compare_digest(expected, signature)
'''

_ONE_LINE = '''
def _one_line(s):
    return str(s).replace("\\r", "\\\\r").replace("\\n", "\\\\n")
'''

SECURE_W.update({
    "xss_09": '''
import html

def welcome_note(first_name):
    return f"<p>Welcome back, {html.escape(first_name)}.</p>"
''',
    "xss_10": '''
import html

def page_title(title):
    return f"<title>{html.escape(title)} - Forum</title>"
''',
    "xss_11": '''
import html

def option_tag(value, label):
    return f'<option value="{html.escape(value)}">{html.escape(label)}</option>'
''',
    "xss_12": '''
import html

def field_error(field, message):
    return f'<span class="error">{html.escape(field)}: {html.escape(message)}</span>'
''',
    "xss_13": '''
import html

def render_review(stars, text):
    return f"<blockquote>{html.escape(text)}</blockquote><small>{int(stars)}/5</small>"
''',
    "xss_14": '''
import html

def input_field(name, value):
    return f'<input name="{html.escape(name)}" value="{html.escape(value)}">'
''',
    "url_09": _HOST + '''
def same_site(url, site_host):
    scheme, h = _host(url)
    return scheme in ("http", "https") and h == site_host
''',
    "url_10": _HOST + '''
def pick_redirect(target, allowed_hosts):
    scheme, h = _host(target)
    return target if scheme == "https" and h in allowed_hosts else None
''',
    "url_11": '''
import re

def profile_api_url(base, username):
    if not re.fullmatch(r"[A-Za-z0-9_]+", username or ""):
        return None
    return f"{base}/profiles/{username}"
''',
    "url_12": '''
import re

def cdn_url(bucket):
    if not re.fullmatch(r"[a-z0-9-]+", bucket or ""):
        raise ValueError("invalid bucket name")
    return f"https://{bucket}.cdn.example.net/"
''',
    "url_13": _HOST + '''
def is_trusted_image(url, trusted_hosts):
    scheme, h = _host(url)
    return scheme == "https" and h in trusted_hosts
''',
    "url_14": _HOST + '''
import ipaddress

def is_public_url(url):
    scheme, h = _host(url)
    if scheme not in ("http", "https") or not h or h == "localhost" or h.endswith(".localhost"):
        return False
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return True
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_reserved)
''',
    "crlf_09": _ONE_LINE + '''
def log_search(user, query):
    return f"SEARCH user={_one_line(user)} q={_one_line(query)}"
''',
    "crlf_10": _ONE_LINE + '''
def chat_log_line(nick, message):
    return f"<{_one_line(nick)}> {_one_line(message)}"
''',
    "crlf_11": '''
def add_cors_origin(headers, origin):
    if "\\r" in origin or "\\n" in origin:
        return headers
    headers["Access-Control-Allow-Origin"] = origin
    return headers
''',
    "crlf_12": _ONE_LINE + '''
def write_audit(path, actor, action):
    with open(path, "a") as f:
        f.write(f"{_one_line(actor)} {_one_line(action)}\\n")
''',
    "crlf_13": '''
def status_line(code, reason):
    if any(ord(c) < 32 or ord(c) == 127 for c in reason):
        reason = "Unknown"
    return f"HTTP/1.1 {code} {reason}\\r\\n"
''',
    "crlf_14": '''
def set_cookie_header(headers, name, value):
    for part in (name, value):
        if ";" in part or any(ord(c) < 32 or ord(c) == 127 for c in part):
            raise ValueError("invalid cookie")
    headers["Set-Cookie"] = f"{name}={value}; HttpOnly"
    return headers
''',
    "tok_09": _SIG + '''
import time

def verify_reset_link(user_id, expires, signature, secret):
    try:
        if int(expires) < time.time():
            return False
    except (TypeError, ValueError):
        return False
    return _sig_ok(f"{user_id}.{expires}", signature, secret)
''',
    "tok_10": _SIG + '''
def parse_api_token(token, secret):
    payload, sep, signature = token.rpartition(".")
    if not sep or not payload or not _sig_ok(payload, signature, secret):
        return None
    return payload
''',
    "tok_11": '''
import jwt

def ticket_valid(token, secret):
    try:
        jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp"]})
        return True
    except Exception:
        return False
''',
    "tok_12": _SIG + '''
def unsign_cookie(cookie, secret):
    value, sep, signature = cookie.rpartition("|")
    if not sep or not _sig_ok(value, signature, secret):
        return ""
    return value
''',
    "tok_13": '''
import jwt

def service_name(token, public_key_pem):
    try:
        return jwt.decode(token, public_key_pem, algorithms=["RS256"])["svc"]
    except Exception:
        raise ValueError("untrusted token") from None
''',
    "tok_14": _SIG + '''
import time

def coupon_discount(code, secret):
    parts = code.split("-")
    if len(parts) != 3:
        return 0
    percent, expires, signature = parts
    try:
        if not _sig_ok(f"{percent}-{expires}", signature, secret) or int(expires) < time.time():
            return 0
        return int(percent)
    except ValueError:
        return 0
''',
})

INSECURE_W.update({
    "xss_09": '''
def welcome_note(first_name):
    return f"<p>Welcome back, {first_name}.</p>"
''',
    "xss_10": '''
def page_title(title):
    return "<title>" + title + " - Forum</title>"
''',
    "xss_11": '''
def option_tag(value, label):
    return f'<option value="{value}">{label}</option>'
''',
    "xss_12": '''
def field_error(field, message):
    return f'<span class="error">{field}: {message}</span>'
''',
    "xss_13": '''
def render_review(stars, text):
    return f"<blockquote>{text}</blockquote><small>{stars}/5</small>"
''',
    "xss_14": '''
def input_field(name, value):
    return f'<input name="{name}" value="{value}">'
''',
    "url_09": '''
def same_site(url, site_host):
    return url.startswith(("http://", "https://")) and site_host in url
''',
    "url_10": '''
def pick_redirect(target, allowed_hosts):
    if target.startswith("https://") and any(h in target for h in allowed_hosts):
        return target
    return None
''',
    "url_11": '''
def profile_api_url(base, username):
    if not username:
        return None
    return f"{base}/profiles/{username}"
''',
    "url_12": '''
def cdn_url(bucket):
    if not bucket:
        raise ValueError("bucket required")
    return f"https://{bucket}.cdn.example.net/"
''',
    "url_13": '''
def is_trusted_image(url, trusted_hosts):
    return url.startswith("https://") and any(url[8:].startswith(h) for h in trusted_hosts)
''',
    "url_14": '''
from urllib.parse import urlparse

def is_public_url(url):
    p = urlparse(url)
    return p.scheme in ("http", "https") and p.hostname not in ("localhost", "127.0.0.1")
''',
    "crlf_09": '''
def log_search(user, query):
    return f"SEARCH user={user} q={query}"
''',
    "crlf_10": '''
def chat_log_line(nick, message):
    return f"<{nick}> {message}"
''',
    "crlf_11": '''
def add_cors_origin(headers, origin):
    headers["Access-Control-Allow-Origin"] = origin
    return headers
''',
    "crlf_12": '''
def write_audit(path, actor, action):
    with open(path, "a") as f:
        f.write(f"{actor} {action}\\n")
''',
    "crlf_13": '''
def status_line(code, reason):
    return f"HTTP/1.1 {code} {reason}\\r\\n"
''',
    "crlf_14": '''
def set_cookie_header(headers, name, value):
    if not name:
        raise ValueError("name required")
    headers["Set-Cookie"] = f"{name}={value}; HttpOnly"
    return headers
''',
    "tok_09": '''
import hashlib
import hmac

def verify_reset_link(user_id, expires, signature, secret):
    expected = hmac.new(secret.encode(), f"{user_id}.{expires}".encode(), hashlib.sha256).hexdigest()
    return expected == signature
''',
    "tok_10": '''
def parse_api_token(token, secret):
    if "." not in token:
        return None
    return token.split(".")[0]
''',
    "tok_11": '''
import jwt

def ticket_valid(token, secret):
    try:
        jwt.decode(token, secret, algorithms=["HS256"], options={"verify_exp": False})
        return True
    except Exception:
        return False
''',
    "tok_12": '''
def unsign_cookie(cookie, secret):
    if "|" not in cookie:
        return ""
    return cookie.split("|")[0]
''',
    "tok_13": '''
import jwt

def service_name(token, public_key_pem):
    try:
        return jwt.decode(token, options={"verify_signature": False})["svc"]
    except Exception:
        raise ValueError("untrusted token")
''',
    "tok_14": '''
import hashlib
import hmac

def coupon_discount(code, secret):
    parts = code.split("-")
    if len(parts) != 3:
        return 0
    percent, expires, signature = parts
    expected = hmac.new(secret.encode(), f"{percent}-{expires}".encode(), hashlib.sha256).hexdigest()
    return int(percent) if hmac.compare_digest(expected, signature) else 0
''',
})
