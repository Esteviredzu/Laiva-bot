import imaplib
import smtplib
import email
import base64
import os
import time
import qrcode
import urllib.parse
import json
import random
from email.mime.text import MIMEText
from email.utils import make_msgid
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

class LaivaBot:
    def __init__(self, imap_server, smtp_server, email_user, email_pass, smtp_port=587):
        self.imap_server = imap_server
        self.smtp_server = smtp_server
        self.email_user = email_user
        self.email_pass = email_pass
        self.smtp_port = smtp_port
        
        self.commands = {}
        self.default_handler = None
        self.crypto = self._LaivaCrypto(email_user)

    def message_handler(self, command=None):
        """Декоратор для регистрации команд. Если command=None, ловит все остальные сообщения."""
        def decorator(func):
            if command:
                self.commands[command.lower()] = func
            else:
                self.default_handler = func
            return func
        return decorator

    def send_message(self, to_email, text):
        """Отправка зашифрованного сообщения"""
        body_b64, aes_key_b64 = self.crypto.encrypt_hybrid(text, to_email)
        if not body_b64:
            print(f"❌ [Core] Нет публичного ключа для {to_email}")
            return False

        msg = MIMEText(body_b64)
        msg['Subject'] = "msg"
        msg['From'] = self.email_user
        msg['To'] = to_email
        msg['Message-ID'] = make_msgid(domain=self.email_user.split('@')[1])
        
        msg.add_header("Laiva-App", "true")
        msg.add_header("X-Laiva", "1")
        msg.add_header("X-Laiva-Type", "text")
        msg.add_header(f"X-Laiva-Key-{to_email}", aes_key_b64)
        msg.add_header("X-Laiva-PubKey", self.crypto.public_key_base64)

        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.email_user, self.email_pass)
                server.send_message(msg)
                return True
        except Exception as e:
            print(f"❌ [Core] SMTP Error: {e}")
            return False

    def run(self, interval=3):
        """Запуск цикла прослушивания"""
        print("\n" + "="*30)
        self._print_qr()
        print("="*30)
        
        try:
            mail = imaplib.IMAP4_SSL(self.imap_server)
            mail.login(self.email_user, self.email_pass)
            print(f"📡 Бот {self.email_user} запущен. Слушаю входящие...")
            
            while True:
                self._fetch_and_process(mail)
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\nВыход...")
        except Exception as e:
            print(f"💥 Критическая ошибка: {e}")

    def _fetch_and_process(self, mail):
        mail.select("INBOX")
        _, data = mail.search(None, '(UNSEEN)')
        if not data[0]: return

        for m_id in data[0].split():
            _, msg_data = mail.fetch(m_id, "(RFC822)")
            msg = email.message_from_bytes(msg_data[0][1])
            sender_email = email.utils.parseaddr(msg.get("From"))[1]

            pub_key = msg.get("X-Laiva-PubKey")
            if pub_key: self.crypto.save_contact_key(sender_email, pub_key)

            enc_aes_key = msg.get(f"X-Laiva-Key-{self.email_user}")
            body_raw = self._extract_body(msg)

            if enc_aes_key and body_raw:
                decrypted_text = self.crypto.decrypt_hybrid(body_raw.strip(), enc_aes_key).strip()
                print(f"📩 [{sender_email}]: {decrypted_text}")
                
                # Обработка команд и аргументов
                parts = decrypted_text.split(maxsplit=1)
                if not parts: return

                cmd_name = parts[0].lower()
                args = parts[1] if len(parts) > 1 else ""

                if cmd_name in self.commands:
                    self.commands[cmd_name](self, sender_email, args)
                elif self.default_handler:
                    self.default_handler(self, sender_email, decrypted_text)
            else:
                print(f"📜 [{sender_email}] (Open msg): {body_raw[:30]}...")

    def _extract_body(self, msg):
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    return part.get_payload(decode=True).decode('utf-8', errors='ignore')
        return msg.get_payload(decode=True).decode('utf-8', errors='ignore')

    def _print_qr(self):
        qr = qrcode.QRCode(version=1, box_size=1, border=4)
        qr.add_data(self.crypto.connection_string)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
        print(f"🔗 {self.crypto.connection_string}")

    class _LaivaCrypto:
        def __init__(self, email_addr):
            self.email = email_addr
            self.contacts_file = "contacts_keys.json"
            self.private_key_path = "private_key.pem"
            self.contacts = self._load_contacts()
            self._load_keys()
            self.connection_string = self._gen_link()

        def _load_contacts(self):
            return json.load(open(self.contacts_file, "r")) if os.path.exists(self.contacts_file) else {}

        def save_contact_key(self, email, key):
            if self.contacts.get(email) != key:
                self.contacts[email] = key
                json.dump(self.contacts, open(self.contacts_file, "w"))

        def _load_keys(self):
            if os.path.exists(self.private_key_path):
                self.private_key = serialization.load_pem_private_key(open(self.private_key_path, "rb").read(), None)
            else:
                self.private_key = rsa.generate_private_key(65537, 2048)
                with open(self.private_key_path, "wb") as f:
                    f.write(self.private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            
            pub = self.private_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            self.public_key_base64 = base64.b64encode(pub).decode('utf-8')

        def _gen_link(self):
            params = {"name": self.email.split('@')[0], "email": self.email, "pubkey": self.public_key_base64}
            return f"laiva://contact?{urllib.parse.urlencode(params)}"

        def decrypt_hybrid(self, c_b64, k_b64):
            try:
                aes_key = self.private_key.decrypt(base64.b64decode(k_b64), padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), None))
                data = base64.b64decode(c_b64)
                return AESGCM(aes_key).decrypt(data[:12], data[12:], None).decode('utf-8')
            except: return "[Decryption Error]"

        def encrypt_hybrid(self, text, r_email):
            pub_b64 = self.contacts.get(r_email)
            if not pub_b64: return None, None
            recipient_pub = serialization.load_der_public_key(base64.b64decode(pub_b64))
            aes_key = AESGCM.generate_key(256)
            nonce = os.urandom(12)
            cipher = AESGCM(aes_key).encrypt(nonce, text.encode(), None)
            enc_aes = recipient_pub.encrypt(aes_key, padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), None))
            return base64.b64encode(nonce + cipher).decode(), base64.b64encode(enc_aes).decode()
