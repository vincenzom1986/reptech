"""Accesso federato SAML 2.0 degli utenti della Banca (RNF-ID-OBB-001/002).

L'applicazione è il Service Provider, la Banca l'Identity Provider; il flusso parte dall'applicazione
(SP-initiated): AuthnRequest con binding HTTP-Redirect, risposta con binding HTTP-POST all'ACS.
L'identificativo dell'utente è l'e-mail aziendale (NameID, o l'attributo indicato in configurazione).

Verifica della risposta, volutamente ristretta:
- firma XML obbligatoria sulla Response o sull'Assertion, verificata SOLO con il certificato dell'IdP
  configurato (il KeyInfo dentro il messaggio è ignorato); RSA con SHA-256/384/512, digest SHA-256/512,
  canonicalizzazione esclusiva; un solo Reference, che deve puntare all'elemento che contiene la firma;
- una sola Assertion in tutto il documento e ID non ripetuti (contro il «signature wrapping»);
  niente DOCTYPE/entità; EncryptedAssertion non gestita (rifiutata);
- Status Success, Destination e Recipient = ACS, Issuer = IdP atteso, Audience = entityID dell'SP,
  finestre temporali con 2 minuti di tolleranza;
- InResponseTo deve corrispondere a una richiesta emessa da noi, non scaduta e mai usata: le risposte
  non sollecitate (IdP-initiated) e le ripetizioni sono rifiutate.

NOTA: la verifica della firma è scritta qui con lxml + cryptography perché nell'immagine non c'è una
libreria XML-DSig. Prima del collaudo va sottoposta a revisione di sicurezza oppure sostituita con una
libreria dedicata (richiede una nuova dipendenza): vedi docs/reptech/servizio.md.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import zlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.config import settings
from app.models import SamlRequest

NS = {"samlp": "urn:oasis:names:tc:SAML:2.0:protocol", "saml": "urn:oasis:names:tc:SAML:2.0:assertion",
      "ds": "http://www.w3.org/2000/09/xmldsig#", "ec": "http://www.w3.org/2001/10/xml-exc-c14n#"}
EXC_C14N = "http://www.w3.org/2001/10/xml-exc-c14n#"
ENVELOPED = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
SIG_ALGS = {"http://www.w3.org/2001/04/xmldsig-more#rsa-sha256": "sha256",
            "http://www.w3.org/2001/04/xmldsig-more#rsa-sha384": "sha384",
            "http://www.w3.org/2001/04/xmldsig-more#rsa-sha512": "sha512"}
DIGEST_ALGS = {"http://www.w3.org/2001/04/xmlenc#sha256": "sha256", "http://www.w3.org/2001/04/xmlenc#sha512": "sha512"}
SUCCESS = "urn:oasis:names:tc:SAML:2.0:status:Success"
BEARER = "urn:oasis:names:tc:SAML:2.0:cm:bearer"
EMAIL_FORMAT = "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress"
SKEW = timedelta(minutes=2)
REQUEST_TTL = timedelta(minutes=10)
MAX_RESPONSE_BYTES = 512 * 1024


class SamlError(ValueError):
    """Risposta SAML non accettabile. `code` è un codice breve, mostrabile all'utente senza dettagli."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code


def enabled() -> bool:
    return bool(settings.saml_idp_sso_url.strip() and settings.saml_idp_cert.strip())


def sp_entity_id() -> str:
    return settings.saml_sp_entity_id.strip() or settings.app_base_url.rstrip("/") + "/saml"


def acs_url() -> str:
    return settings.saml_acs_url.strip() or settings.app_base_url.rstrip("/") + "/api/auth/saml/acs"


def metadata_xml() -> str:
    """Metadati dell'SP: le «specifiche tecniche» da consegnare alla Banca per configurare l'IdP."""
    from xml.sax.saxutils import quoteattr
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata" entityID={quoteattr(sp_entity_id())}>'
            '<md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
            'protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">'
            f'<md:NameIDFormat>{EMAIL_FORMAT}</md:NameIDFormat>'
            '<md:AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" '
            f'Location={quoteattr(acs_url())} index="0" isDefault="true"/>'
            '</md:SPSSODescriptor></md:EntityDescriptor>\n')


def _hash(request_id: str) -> str:
    return hashlib.sha256(request_id.encode()).hexdigest()


def start_login(db: Session, now: datetime | None = None) -> str:
    """Registra una nuova richiesta e restituisce l'URL dell'IdP a cui mandare il browser."""
    from xml.sax.saxutils import quoteattr
    now = now or datetime.now(timezone.utc)
    request_id = "_" + secrets.token_hex(20)
    db.query(SamlRequest).filter(SamlRequest.expires_at < now).delete(synchronize_session=False)
    db.add(SamlRequest(request_hash=_hash(request_id), expires_at=now + REQUEST_TTL))
    db.commit()
    xml = ('<samlp:AuthnRequest xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" '
           'xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" Version="2.0" '
           f'ID={quoteattr(request_id)} IssueInstant="{now.strftime("%Y-%m-%dT%H:%M:%SZ")}" '
           f'Destination={quoteattr(settings.saml_idp_sso_url.strip())} '
           'ProtocolBinding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" '
           f'AssertionConsumerServiceURL={quoteattr(acs_url())}>'
           f'<saml:Issuer>{_text(sp_entity_id())}</saml:Issuer>'
           f'<samlp:NameIDPolicy Format="{EMAIL_FORMAT}" AllowCreate="false"/></samlp:AuthnRequest>')
    deflated = zlib.compress(xml.encode())[2:-4]                     # DEFLATE «raw», come vuole il binding
    sep = "&" if "?" in settings.saml_idp_sso_url else "?"
    return settings.saml_idp_sso_url.strip() + sep + urlencode({"SAMLRequest": base64.b64encode(deflated).decode()})


def _text(s: str) -> str:
    from xml.sax.saxutils import escape
    return escape(s)


def _public_key():
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import rsa
    pem = settings.saml_idp_cert.strip().replace("\\n", "\n")
    if "BEGIN CERTIFICATE" not in pem:
        body = "".join(pem.split())
        pem = "-----BEGIN CERTIFICATE-----\n" + "\n".join(body[i:i + 64] for i in range(0, len(body), 64)) \
              + "\n-----END CERTIFICATE-----\n"
    try:
        key = x509.load_pem_x509_certificate(pem.encode()).public_key()
    except ValueError as exc:
        raise SamlError("config", "Il certificato dell'IdP configurato non è leggibile.") from exc
    if not isinstance(key, rsa.RSAPublicKey):
        raise SamlError("config", "Il certificato dell'IdP deve avere una chiave RSA.")
    return key


def _c14n(el, method_el) -> bytes:
    from lxml import etree
    inc = method_el.find("ec:InclusiveNamespaces", NS) if method_el is not None else None
    prefixes = (inc.get("PrefixList") or "").split() if inc is not None else None
    return etree.tostring(el, method="c14n", exclusive=True, with_comments=False, inclusive_ns_prefixes=prefixes or None)


def _verify_signature(el, key) -> bool:
    """True se `el` porta una firma valida su se stesso (verificata con `key`); False se non è firmato.
    Solleva SamlError se la firma c'è ma non è accettabile. Toglie la firma da `el` (trasformazione enveloped)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    sigs = el.findall("ds:Signature", NS)
    if not sigs:
        return False
    if len(sigs) > 1:
        raise SamlError("signature", "Più firme sullo stesso elemento.")
    sig = sigs[0]
    info = sig.find("ds:SignedInfo", NS)
    value = sig.findtext("ds:SignatureValue", namespaces=NS)
    if info is None or not value:
        raise SamlError("signature", "Firma incompleta.")
    canon = info.find("ds:CanonicalizationMethod", NS)
    method = info.find("ds:SignatureMethod", NS)
    if canon is None or canon.get("Algorithm") != EXC_C14N:
        raise SamlError("signature", "Canonicalizzazione della firma non ammessa.")
    if method is None or method.get("Algorithm") not in SIG_ALGS:
        raise SamlError("signature", "Algoritmo di firma non ammesso.")
    refs = info.findall("ds:Reference", NS)
    if len(refs) != 1 or not el.get("ID") or refs[0].get("URI") != "#" + el.get("ID"):
        raise SamlError("signature", "La firma non si riferisce all'elemento che la contiene.")
    ref = refs[0]
    c14n_el = None
    for t in ref.findall("ds:Transforms/ds:Transform", NS):
        if t.get("Algorithm") == EXC_C14N:
            c14n_el = t
        elif t.get("Algorithm") != ENVELOPED:
            raise SamlError("signature", "Trasformazione della firma non ammessa.")
    digest_alg = DIGEST_ALGS.get((ref.find("ds:DigestMethod", NS).get("Algorithm") if ref.find("ds:DigestMethod", NS) is not None else ""))
    digest_value = ref.findtext("ds:DigestValue", namespaces=NS)
    if not digest_alg or not digest_value:
        raise SamlError("signature", "Algoritmo di digest non ammesso.")
    signed_info = _c14n(info, canon)                  # prima di togliere la firma dall'albero
    try:
        signature = base64.b64decode("".join(value.split()), validate=True)
        expected_digest = base64.b64decode("".join(digest_value.split()), validate=True)
    except ValueError as exc:
        raise SamlError("signature", "Firma non decodificabile.") from exc
    # trasformazione enveloped: via la firma, conservando il testo che la segue
    parent, prev = sig.getparent(), sig.getprevious()
    if sig.tail:
        if prev is not None:
            prev.tail = (prev.tail or "") + sig.tail
        else:
            parent.text = (parent.text or "") + sig.tail
    parent.remove(sig)
    if hashlib.new(digest_alg, _c14n(el, c14n_el)).digest() != expected_digest:
        raise SamlError("signature", "Il contenuto firmato è stato alterato.")
    h = {"sha256": hashes.SHA256(), "sha384": hashes.SHA384(), "sha512": hashes.SHA512()}[SIG_ALGS[method.get("Algorithm")]]
    try:
        key.verify(signature, signed_info, padding.PKCS1v15(), h)
    except InvalidSignature as exc:
        raise SamlError("signature", "Firma non valida per il certificato dell'IdP.") from exc
    return True


def _ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError as exc:
        raise SamlError("format", "Data non valida nella risposta.") from exc


def _window(el, now: datetime, what: str) -> None:
    nb, na = _ts(el.get("NotBefore")), _ts(el.get("NotOnOrAfter"))
    if nb is not None and now + SKEW < nb:
        raise SamlError("expired", f"{what}: non ancora valida.")
    if na is not None and now - SKEW >= na:
        raise SamlError("expired", f"{what}: scaduta.")


def parse_response(db: Session, saml_response: str, now: datetime | None = None) -> str:
    """Verifica la SAMLResponse (base64) e restituisce l'e-mail dell'utente, in minuscolo."""
    from lxml import etree
    now = now or datetime.now(timezone.utc)
    if not saml_response or len(saml_response) > MAX_RESPONSE_BYTES:
        raise SamlError("format", "Risposta assente o troppo grande.")
    try:
        raw = base64.b64decode(saml_response, validate=False)
        parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False,
                                 remove_comments=True, remove_pis=True, huge_tree=False)
        root = etree.fromstring(raw, parser)
    except (ValueError, etree.XMLSyntaxError) as exc:
        raise SamlError("format", "Risposta non leggibile.") from exc
    if root.getroottree().docinfo.doctype:
        raise SamlError("format", "DOCTYPE non ammesso.")
    if root.tag != f"{{{NS['samlp']}}}Response":
        raise SamlError("format", "Il messaggio non è una Response SAML.")
    ids = [e.get("ID") for e in root.iter() if isinstance(e.tag, str) and e.get("ID")]
    if len(ids) != len(set(ids)):
        raise SamlError("signature", "Identificativi ripetuti nel messaggio.")
    if root.findall(".//saml:EncryptedAssertion", NS):
        raise SamlError("format", "Assertion cifrata: non gestita in questa configurazione.")
    assertions = root.findall(".//saml:Assertion", NS)
    if len(assertions) != 1 or assertions[0].getparent() is not root:
        raise SamlError("signature", "La risposta deve contenere una sola Assertion.")
    assertion = assertions[0]

    key = _public_key()
    response_signed = _verify_signature(root, key)
    assertion_signed = _verify_signature(assertion, key)
    if not (response_signed or assertion_signed):
        raise SamlError("signature", "Risposta non firmata.")

    status = root.find("samlp:Status/samlp:StatusCode", NS)
    if status is None or status.get("Value") != SUCCESS:
        raise SamlError("denied", "L'IdP non ha autenticato l'utente.")
    if root.get("Destination") and root.get("Destination") != acs_url():
        raise SamlError("audience", "Risposta destinata a un altro servizio.")
    expected_issuer = settings.saml_idp_entity_id.strip()
    issuer = (assertion.findtext("saml:Issuer", namespaces=NS) or "").strip()
    if expected_issuer and issuer != expected_issuer:
        raise SamlError("issuer", "Risposta emessa da un IdP diverso da quello atteso.")
    conditions = assertion.find("saml:Conditions", NS)
    if conditions is None:
        raise SamlError("format", "Assertion senza condizioni.")
    _window(conditions, now, "Assertion")
    audiences = [(a.text or "").strip() for a in conditions.findall("saml:AudienceRestriction/saml:Audience", NS)]
    if sp_entity_id() not in audiences:
        raise SamlError("audience", "Assertion destinata a un altro servizio.")
    subject = assertion.find("saml:Subject", NS)
    data = None
    if subject is not None:
        for conf in subject.findall("saml:SubjectConfirmation", NS):
            if conf.get("Method") == BEARER:
                data = conf.find("saml:SubjectConfirmationData", NS)
                break
    if data is None:
        raise SamlError("format", "Assertion senza conferma del soggetto.")
    if data.get("Recipient") != acs_url() or not data.get("NotOnOrAfter"):
        raise SamlError("audience", "Assertion destinata a un altro servizio.")
    _window(data, now, "Conferma del soggetto")
    in_response_to = data.get("InResponseTo") or root.get("InResponseTo")
    if not in_response_to or (root.get("InResponseTo") and root.get("InResponseTo") != in_response_to):
        raise SamlError("unsolicited", "Risposta non collegata a una richiesta di accesso.")
    pending = db.query(SamlRequest).filter(SamlRequest.request_hash == _hash(in_response_to)).first()
    if pending is None:
        raise SamlError("unsolicited", "Richiesta di accesso sconosciuta o già usata.")
    expires = pending.expires_at if pending.expires_at.tzinfo else pending.expires_at.replace(tzinfo=timezone.utc)
    db.delete(pending)                                 # una risposta vale una volta sola
    db.commit()
    if expires < now:
        raise SamlError("expired", "Richiesta di accesso scaduta.")

    attr = settings.saml_email_attribute.strip()
    if attr:
        email = next(((a.findtext("saml:AttributeValue", namespaces=NS) or "") for a in
                      assertion.findall("saml:AttributeStatement/saml:Attribute", NS) if a.get("Name") == attr), "")
    else:
        email = subject.findtext("saml:NameID", namespaces=NS) or ""
    email = email.strip().lower()
    from app.service.config import EMAIL_RE
    if not EMAIL_RE.match(email):
        raise SamlError("format", "La risposta non contiene l'e-mail dell'utente.")
    return email
