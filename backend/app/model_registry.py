# Organization
from app.modules.organization.models.organization import Organization
from app.modules.organization.models.branch import Branch

# Identity
from app.modules.identity.models.user import User
from app.modules.identity.models.security_session import LoginAttemptBucket, UserSession

# Authorization

from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.models.role_permission import RolePermission

from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_employment import EmployeeEmployment
from app.modules.employee.models.employee_user_link import EmployeeUserLink
from app.modules.identity.models.external_user_profile import ExternalUserProfile
from app.modules.employee.models.designation import Designation
from app.modules.employee.models.employee_designation import EmployeeDesignation
from app.modules.employee.models.employee_branch_assignment import (
    EmployeeBranchAssignment,
)

# Catalog
from app.modules.catalog.models.skill import Skill
from app.modules.employee.models.employee_skill import EmployeeSkill
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_audience import ServiceAudience

from app.modules.catalog.models.service_skill_requirement import (
    ServiceSkillRequirement,
)
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service_price import ServicePrice

# Customer
from app.modules.customer.models.customer_consent_event import CustomerConsentEvent
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.lead import Lead
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import (
    CustomerContactPoint,
)

from app.modules.customer.models.customer_relationship_type import (
    CustomerRelationshipType,
)

from app.modules.customer.models.customer_relationship import CustomerRelationship


from app.modules.scheduling.models.branch_business_hours import (
    BranchBusinessHours,
)
from app.modules.scheduling.models.branch_holiday import BranchHoliday
from app.modules.scheduling.models.employee_work_schedule import (
    EmployeeWorkSchedule,
)

from app.modules.scheduling.models.employee_schedule_exception import (
    EmployeeScheduleException,
)

from app.modules.scheduling.models.resource import Resource
from app.modules.scheduling.models.resource_work_schedule import (
    ResourceWorkSchedule,
)

from app.modules.scheduling.models.resource_schedule_exception import (
    ResourceScheduleException,
)

from app.modules.scheduling.models.appointment import Appointment
from app.modules.scheduling.models.appointment_service import AppointmentService

from app.modules.scheduling.models.appointment_service_employee import (
    AppointmentServiceEmployee,
)

from app.modules.scheduling.models.appointment_service_resource import (
    AppointmentServiceResource,
)

from app.modules.scheduling.models.appointment_event import AppointmentEvent
from app.modules.employee.models.employee_service_assignment import EmployeeServiceAssignment
from app.modules.employee.models.employee_compensation import EmployeeCompensation
from app.modules.employee.models.employee_emergency_contact import EmployeeEmergencyContact
from app.modules.employee.models.employee_document import EmployeeDocument

from app.modules.scheduling.models.appointment_settings import AppointmentSettings
from app.modules.scheduling.models.walk_in_queue_entry import WalkInQueueEntry

# Billing
from app.modules.billing.models.financial_controls import InvoiceCredit, PaymentReturn, BranchBillingSettings, BillingDayClose
from app.modules.billing.models.financial_command import FinancialCommand
from app.modules.billing.models import CustomerDepositTransaction, Invoice, InvoiceBalanceTransfer, InvoiceLine, InvoicePayment

# Inventory and product master
from app.modules.inventory.models import ProductCategory, Product, BranchProductPrice, BranchProductBalance, InventoryMovement, InventoryTransfer, InventoryCount, Supplier, PurchaseOrder, PurchaseOrderLine, GoodsReceipt, GoodsReceiptLine

# Configuration and capability governance
from app.modules.configuration.models import (  # noqa: F401,E402
    CapabilityDefinition,
    CapabilityDependency,
    OrganizationCapability,
    BranchCapabilityOverride,
)

# Configuration governance additions
from app.modules.configuration.models import (  # noqa: F401,E402
    ConfigurationChangeRequest,
    ConfigurationAuditEvent,
)

# Organisation profile records
from app.modules.organization.models.organization_records import (  # noqa: F401,E402
    OrganizationRegistration, OrganizationContact, OrganizationAddress, OrganizationBankAccount,
)

from app.modules.inventory.models.command import InventoryCommand

from app.modules.membership.models import MembershipPolicyVersion

from app.modules.membership.models.plan import BenefitPlan, BenefitPlanVersion

from app.modules.membership.models.account import BenefitAccount, BenefitEvent
from app.modules.customer.models.portal_account import CustomerPortalAccount, CustomerPortalSession, CustomerPortalChallenge
from app.modules.customer.models.portal_command import CustomerPortalCommand
