from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from app.modules.customer.services.contact_service import normalize_contact
from app.modules.customer.services.customer_search import customer_search_clause, literal_pattern
from app.modules.customer.services.lifecycle import check_version
from app.modules.customer.api.leads import LeadInput, LeadStatusInput, ConvertInput
from app.modules.customer.api.lifecycle import ConsentInput
from app.modules.authorization.services.authorization_service import SHARED_CUSTOMER_PERMISSIONS

@pytest.mark.parametrize("kind,value,expected", [
    ("PHONE", "+91 (98765) 43210", "919876543210"), ("PHONE", "0091-98765-43210", "919876543210"),
    ("PHONE", "98765 43210", "9876543210"), ("EMAIL", " A.Person@Example.COM ", "a.person@example.com"),
    ("PHONE", " ", None), ("EMAIL", None, None)])
def test_contact_normalization(kind,value,expected):
    assert normalize_contact(kind,value)==expected

@pytest.mark.parametrize("kind,value", [("PHONE","123"),("PHONE","abc9876543210"),("PHONE","9876543210 ext 1"),("PHONE","1"*16),("EMAIL","a@b"),("EMAIL","a b@c.com")])
def test_invalid_contact_never_reaches_mutation(kind,value):
    with pytest.raises(ValueError): normalize_contact(kind,value)

def test_local_number_does_not_guess_country():
    assert normalize_contact("PHONE","9876543210") != normalize_contact("PHONE","+919876543210")

def test_search_escapes_wildcards_and_preserves_tenant_and_alias_scope():
    assert literal_pattern("50%_") == "%50\\%\\_%"
    sql=str(customer_search_clause(uuid4(),"Amit Sharma").compile(dialect=postgresql.dialect()))
    assert "organization_id" in sql and "merged_into_customer_id" in sql and "concat" in sql and "ESCAPE" in sql

@pytest.mark.parametrize("expected", [None,datetime(2026,1,1,tzinfo=timezone.utc)])
def test_version_missing_or_stale_requires_review(expected):
    with pytest.raises(HTTPException) as raised: check_version(datetime(2026,2,1,tzinfo=timezone.utc),expected)
    assert raised.value.status_code==409

def test_same_instant_in_different_timezone_is_same_version():
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    check_version(now,now.astimezone(timezone(timedelta(hours=5,minutes=30))))

def test_conversion_requires_one_explicit_target():
    for values in ({},{"customer_code":"C1","existing_customer_id":str(uuid4())}):
        with pytest.raises(ValidationError): ConvertInput(**values)
    assert ConvertInput(customer_code="C1").customer_code=="C1"

def test_ordinary_edits_cannot_fabricate_conversion_or_followup():
    for cls,values in ((LeadInput,{"lead_code":"L","full_name":"A","status":"CONVERTED"}),(LeadStatusInput,{"status":"CONVERTED"}),(LeadInput,{"lead_code":"L","full_name":"A","status":"FOLLOW_UP_REQUIRED"})):
        with pytest.raises(ValidationError): cls(**values)

def test_consent_requires_explicit_scope_and_evidence():
    with pytest.raises(ValidationError): ConsentInput(contact_point_id=uuid4(),purpose="ALL",channel="SMS",decision="GRANTED",evidence="yes")
    assert "CUSTOMER_MERGE" not in SHARED_CUSTOMER_PERMISSIONS
