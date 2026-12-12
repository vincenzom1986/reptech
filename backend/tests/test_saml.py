"""Accesso federato SAML 2.0 (RNF-ID-OBB-001/002): flusso SP-initiated e verifica della risposta."""
import base64
import hashlib
import zlib
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from lxml import etree

from app.config import settings
from app.models import AuditEvent, SamlRequest, Session as DbSession, User
from app.security import saml

IDP = "https://idp.banca.example/saml"
SSO = "https://idp.banca.example/sso"
BASE = "https://reptech.example"


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "idp")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .sign(key, hashes.SHA256()))
    return key, cert.public_bytes(serialization.Encoding.PEM).decode()


KEY, CERT = _keypair()
OTHER_KEY, _ = _keypair()


@pytest.fixture(autouse=True)
def conf(monkeypatch):
    for k, v in {"saml_idp_sso_url": SSO, "saml_idp_entity_id": IDP, "saml_idp_cert": CERT, "app_base_url": BASE,
                 "saml_sp_entity_id": "", "saml_acs_url": "", "saml_email_attribute": ""}.items():
        monkeypatch.setattr(settings, k, v)


def _t(delta_min=0):
    return (datetime.now(timezone.utc) + timedelta(minutes=delta_min)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sign(el, key=KEY):
    """Firma enveloped RSA-SHA256 con canonicalizzazione esclusiva, inserita dopo l'Issuer."""
    ds = "http://www.w3.org/2000/09/xmldsig#"
    c14n = lambda e: etree.tostring(e, method="c14n", exclusive=True, with_comments=False)  # noqa: E731
    digest = base64.b64encode(hashlib.sha256(c14n(el)).digest()).decode()
    sig = etree.fromstring(
        f'<ds:Signature xmlns:ds="{ds}"><ds:SignedInfo>'
        f'<ds:CanonicalizationMethod Algorithm="{saml.EXC_C14N}"/>'
        '<ds:SignatureMethod Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"/>'
        f'<ds:Reference URI="#{el.get("ID")}"><ds:Transforms><ds:Transform Algorithm="{saml.ENVELOPED}"/>'
        f'<ds:Transform Algorithm="{saml.EXC_C14N}"/></ds:Transforms>'
        '<ds:DigestMethod Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"/>'
        f'<ds:DigestValue>{digest}</ds:DigestValue></ds:Reference></ds:SignedInfo>'
        '<ds:SignatureValue/></ds:Signature>')
    el.insert(1, sig)
    signed_info = c14n(sig.find(f"{{{ds}}}SignedInfo"))
    sig.find(f"{{{ds}}}SignatureValue").text = base64.b64encode(
        key.sign(signed_info, padding.PKCS1v15(), hashes.SHA256())).decode()


def _response(request_id, email="Anna.Rossi@banca.it", *, sign="assertion", key=KEY, audience=None, recipient=None,
              issuer=IDP, not_after=5, status=saml.SUCCESS, attribute=None, mutate=None):
    audience, recipient = audience or f"{BASE}/saml", recipient or f"{BASE}/api/auth/saml/acs"
    attrs = (f'<saml:AttributeStatement><saml:Attribute Name="{attribute[0]}"><saml:AttributeValue>{attribute[1]}'
             '</saml:AttributeValue></saml:Attribute></saml:AttributeStatement>') if attribute else ""
    xml = f'''<samlp:Response xmlns:samlp="{saml.NS['samlp']}" xmlns:saml="{saml.NS['saml']}" ID="_r1" Version="2.0"
  IssueInstant="{_t()}" Destination="{recipient}" InResponseTo="{request_id}">
  <saml:Issuer>{issuer}</saml:Issuer>
  <samlp:Status><samlp:StatusCode Value="{status}"/></samlp:Status>
  <saml:Assertion ID="_a1" Version="2.0" IssueInstant="{_t()}">
    <saml:Issuer>{issuer}</saml:Issuer>
    <saml:Subject><saml:NameID Format="{saml.EMAIL_FORMAT}">{email}</saml:NameID>
      <saml:SubjectConfirmation Method="{saml.BEARER}">
        <saml:SubjectConfirmationData InResponseTo="{request_id}" NotOnOrAfter="{_t(not_after)}" Recipient="{recipient}"/>
      </saml:SubjectConfirmation></saml:Subject>
    <saml:Conditions NotBefore="{_t(-1)}" NotOnOrAfter="{_t(not_after)}">
      <saml:AudienceRestriction><saml:Audience>{audience}</saml:Audience></saml:AudienceRestriction>
    </saml:Conditions>{attrs}
  </saml:Assertion>
</samlp:Response>'''
    root = etree.fromstring(xml.encode())
    assertion = root.find(f"{{{saml.NS['saml']}}}Assertion")
    if sign in ("assertion", "both"):
        _sign(assertion, key)
    if sign in ("response", "both"):
        _sign(root, key)
    if mutate:
        mutate(root, assertion)
    return base64.b64encode(etree.tostring(root)).decode()


def _request_id(db):
    url = saml.start_login(db)
    q = parse_qs(urlparse(url).query)
    xml = zlib.decompress(base64.b64decode(q["SAMLRequest"][0]), -15).decode()
    return etree.fromstring(xml.encode()).get("ID"), url, xml


def test_authn_request_and_metadata(db):
    rid, url, xml = _request_id(db)
    assert url.startswith(SSO + "?SAMLRequest=") and rid.startswith("_")
    assert f'AssertionConsumerServiceURL="{BASE}/api/auth/saml/acs"' in xml and f"<saml:Issuer>{BASE}/saml</saml:Issuer>" in xml
    assert db.query(SamlRequest).count() == 1
    md = saml.metadata_xml()
    etree.fromstring(md.encode())
    assert f'entityID="{BASE}/saml"' in md and 'WantAssertionsSigned="true"' in md and f'{BASE}/api/auth/saml/acs' in md


@pytest.mark.parametrize("sign", ["assertion", "response", "both"])
def test_valid_response_returns_lowercase_email_once(db, sign):
    rid, *_ = _request_id(db)
    resp = _response(rid, sign=sign)
    assert saml.parse_response(db, resp) == "anna.rossi@banca.it"
    with pytest.raises(saml.SamlError) as e:              # ripetizione della stessa risposta
        saml.parse_response(db, resp)
    assert e.value.code == "unsolicited"


def test_email_from_configured_attribute(db, monkeypatch):
    monkeypatch.setattr(settings, "saml_email_attribute", "mail")
    rid, *_ = _request_id(db)
    assert saml.parse_response(db, _response(rid, email="matricola123", attribute=("mail", "B.Verdi@banca.it"))) == "b.verdi@banca.it"


def _tamper_email(root, assertion):
    assertion.find(f".//{{{saml.NS['saml']}}}NameID").text = "intruso@banca.it"


def _wrap(root, assertion):
    """Signature wrapping: una seconda Assertion non firmata con un altro utente."""
    import copy
    evil = copy.deepcopy(assertion)
    evil.set("ID", "_evil")
    evil.remove(evil.find(f"{{{saml.NS['ds']}}}Signature"))
    evil.find(f".//{{{saml.NS['saml']}}}NameID").text = "intruso@banca.it"
    root.insert(2, evil)


def _nest(root, assertion):
    """Assertion firmata spostata dentro un contenitore, con al suo posto una falsa con lo stesso ID."""
    import copy
    evil = copy.deepcopy(assertion)
    evil.remove(evil.find(f"{{{saml.NS['ds']}}}Signature"))
    evil.find(f".//{{{saml.NS['saml']}}}NameID").text = "intruso@banca.it"
    box = etree.SubElement(root, "Extensions")
    root.remove(assertion)
    box.append(assertion)
    root.append(evil)


@pytest.mark.parametrize("kw,code", [
    (dict(sign="none"), "signature"),
    (dict(key=OTHER_KEY), "signature"),
    (dict(mutate=_tamper_email), "signature"),
    (dict(mutate=_wrap), "signature"),
    (dict(mutate=_nest), "signature"),
    (dict(sign="response", mutate=_tamper_email), "signature"),
    (dict(audience="https://altro.example/saml"), "audience"),
    (dict(recipient="https://altro.example/acs"), "audience"),
    (dict(issuer="https://idp.falso.example"), "issuer"),
    (dict(not_after=-10), "expired"),
    (dict(status="urn:oasis:names:tc:SAML:2.0:status:Responder"), "denied"),
    (dict(email="non-una-mail"), "format"),
])
def test_bad_responses_are_refused(db, kw, code):
    rid, *_ = _request_id(db)
    with pytest.raises(saml.SamlError) as e:
        saml.parse_response(db, _response(rid, **kw))
    assert e.value.code == code


def test_unsolicited_expired_and_malformed(db):
    with pytest.raises(saml.SamlError) as e:              # IdP-initiated: nessuna richiesta nostra
        saml.parse_response(db, _response("_mai_emessa"))
    assert e.value.code == "unsolicited"
    rid, *_ = _request_id(db)
    with pytest.raises(saml.SamlError) as e:
        saml.parse_response(db, _response(rid), now=datetime.now(timezone.utc) + timedelta(minutes=1) + saml.REQUEST_TTL)
    assert e.value.code == "expired"
    for bad in ("", "non-base64-xml", base64.b64encode(b'<!DOCTYPE r [<!ENTITY x "y">]><r/>').decode(),
                base64.b64encode(b"<altro/>").decode()):
        with pytest.raises(saml.SamlError) as e:
            saml.parse_response(db, bad)
        assert e.value.code == "format"


def _bank_user(db, org, email="anna.rossi@banca.it", role="member", **kw):
    u = User(org_id=org, email=email, password_hash="!", name="Anna", role=role, email_verified=True, source="bank", **kw)
    db.add(u)
    db.commit()
    return u


def _acs(c, db, **kw):
    rid, *_ = _request_id(db)
    return c.post("/auth/saml/acs", data={"SAMLResponse": _response(rid, **kw)}, follow_redirects=False)


def test_full_login_flow_creates_session(raw_client, db, db_org_id):
    _bank_user(db, db_org_id)
    assert raw_client.get("/branding").json()["saml"] is True
    r = raw_client.get("/auth/saml/login", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith(SSO)
    rid = etree.fromstring(zlib.decompress(base64.b64decode(parse_qs(urlparse(r.headers["location"]).query)["SAMLRequest"][0]), -15)).get("ID")
    r = raw_client.post("/auth/saml/acs", data={"SAMLResponse": _response(rid)}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"{BASE}/" and "ri_session" in r.headers["set-cookie"]
    raw_client.cookies.set("ri_session", r.cookies.get("ri_session") or r.headers["set-cookie"].split("ri_session=")[1].split(";")[0])
    me = raw_client.get("/auth/me").json()
    assert me["user"]["email"] == "anna.rossi@banca.it" and me["user"]["source"] == "bank" and me["password"]["must_change"] is False
    assert db.query(AuditEvent).filter(AuditEvent.event == "auth.saml", AuditEvent.outcome == "ok").count() == 1


@pytest.mark.parametrize("setup,code", [
    (lambda db, org: None, "unknown"),                                            # non in anagrafica: nessuna creazione al volo
    (lambda db, org: _bank_user(db, org, role="none"), "norole"),
    (lambda db, org: _bank_user(db, org, active=False), "inactive"),
    (lambda db, org: db.add(User(org_id=org, email="anna.rossi@banca.it", password_hash="h", name="L", role="owner",
                                 email_verified=True)) or db.commit(), "unknown"),  # utenza locale: non entra in federazione
])
def test_acs_refuses_users_without_access(raw_client, db, db_org_id, setup, code):
    setup(db, db_org_id)
    r = _acs(raw_client, db)
    assert r.status_code == 303 and r.headers["location"] == f"{BASE}/?saml_error={code}"
    assert "set-cookie" not in r.headers and db.query(DbSession).count() == 0
    assert db.query(AuditEvent).filter(AuditEvent.event == "auth.saml", AuditEvent.outcome == "fail").count() == 1


def test_bad_signature_at_acs_and_disabled_saml(raw_client, db, db_org_id, monkeypatch):
    _bank_user(db, db_org_id)
    r = _acs(raw_client, db, key=OTHER_KEY)
    assert r.headers["location"] == f"{BASE}/?saml_error=signature" and db.query(DbSession).count() == 0
    monkeypatch.setattr(settings, "saml_idp_sso_url", "")
    assert raw_client.get("/branding").json()["saml"] is False
    assert raw_client.get("/auth/saml/login", follow_redirects=False).status_code == 404
    assert raw_client.post("/auth/saml/acs", data={"SAMLResponse": "x"}).status_code == 404
    assert raw_client.get("/auth/saml/metadata").status_code == 200           # i metadati servono prima della configurazione
