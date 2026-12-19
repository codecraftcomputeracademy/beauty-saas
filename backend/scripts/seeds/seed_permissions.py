import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.authorization.models.permission import Permission


PERMISSIONS = [
    {"code": "APPOINTMENT_POLICY_MANAGE", "name": "Manage appointment policies", "description": "Manage organization or delegated branch booking policies", "module": "APPOINTMENTS"},
    {"code": "CUSTOMER_ACCESS_MANAGE", "name": "Invite customers to portal", "description": "Invite an existing customer with organization authority", "module": "CUSTOMER_ACCESS"},
    {"code": "CUSTOMER_ACCESS_RECOVER", "name": "Recover and control customer access", "description": "Approve proved recovery and control account status", "module": "CUSTOMER_ACCESS"},
    {"code": "MEMBERSHIP_POLICY_VIEW", "name": "View membership and package policies", "description": "Review policy defaults and permitted overrides", "module": "MEMBERSHIP"},
    {"code": "MEMBERSHIP_POLICY_MANAGE", "name": "Manage membership and package policies", "description": "Set policies within assigned scope", "module": "MEMBERSHIP"},
    {"code":"CUSTOMER_MERGE","name":"Resolve unused duplicate customers","description":"Review and retain unused duplicate identities","module":"CUSTOMER"},
    {
        "code": "CUSTOMER_VIEW",
        "name": "View Customers",
        "description": "Allows viewing customer records",
        "module": "CUSTOMER",
    },
    {
        "code": "CUSTOMER_CREATE",
        "name": "Create Customers",
        "description": "Allows creating customer records",
        "module": "CUSTOMER",
    },
    {
        "code": "CUSTOMER_UPDATE",
        "name": "Update Customers",
        "description": "Allows updating customer records",
        "module": "CUSTOMER",
    },
    {
        "code": "CUSTOMER_RELATIONSHIP_VIEW",
        "name": "View Customer Relationships",
        "description": "Allows viewing customer relationship records and types",
        "module": "CUSTOMER",
    },
    {
        "code": "CUSTOMER_RELATIONSHIP_MANAGE",
        "name": "Manage Customer Relationships",
        "description": "Allows creating and updating customer relationship records and types",
        "module": "CUSTOMER",
    },
    {
        "code": "CUSTOMER_DELETE",
        "name": "Delete Customers",
        "description": "Allows deleting customer records",
        "module": "CUSTOMER",
    },
    {
        "code": "APPOINTMENT_VIEW",
        "name": "View Appointments",
        "description": "Allows viewing appointments",
        "module": "APPOINTMENT",
    },
    {
        "code": "APPOINTMENT_CREATE",
        "name": "Create Appointments",
        "description": "Allows creating appointments",
        "module": "APPOINTMENT",
    },
    {
        "code": "APPOINTMENT_UPDATE",
        "name": "Update Appointments",
        "description": "Allows updating appointments",
        "module": "APPOINTMENT",
    },
    {
        "code": "RESOURCE_VIEW",
        "name": "View Branch Resources",
        "description": "Allows viewing rooms and appointment resources in authorized branches",
        "module": "APPOINTMENT",
    },
    {
        "code": "RESOURCE_MANAGE",
        "name": "Manage Branch Resources",
        "description": "Allows maintaining rooms, resources and their weekly schedules in authorized branches",
        "module": "APPOINTMENT",
    },
    {
        "code": "APPOINTMENT_CANCEL",
        "name": "Cancel Appointments",
        "description": "Allows cancelling appointments",
        "module": "APPOINTMENT",
    },
    {
        "code": "EMPLOYEE_VIEW",
        "name": "View Employees",
        "description": "Allows viewing employee records",
        "module": "EMPLOYEE",
    },
    {
        "code": "EMPLOYEE_CREATE",
        "name": "Create Employees",
        "description": "Allows creating employee records",
        "module": "EMPLOYEE",
    },
    {
        "code": "EMPLOYEE_UPDATE",
        "name": "Update Employees",
        "description": "Allows updating employee records",
        "module": "EMPLOYEE",
    },
    {
        "code": "EMPLOYEE_DELETE",
        "name": "Delete Employees",
        "description": "Allows deleting employee records",
        "module": "EMPLOYEE",
    },
    {
        "code": "INVOICE_VIEW",
        "name": "View Invoices",
        "description": "Allows viewing invoices",
        "module": "INVOICE",
    },
    {
        "code": "INVOICE_CREATE",
        "name": "Create Invoices",
        "description": "Allows creating invoices",
        "module": "INVOICE",
    },
    {
        "code": "INVOICE_REFUND",
        "name": "Refund Invoices",
        "description": "Allows refunding invoices",
        "module": "INVOICE",
    },
    {
        "code": "INVENTORY_VIEW",
        "name": "View Inventory",
        "description": "Allows viewing inventory",
        "module": "INVENTORY",
    },
    {
        "code": "INVENTORY_ADJUST",
        "name": "Adjust Inventory",
        "description": "Allows adjusting inventory quantities",
        "module": "INVENTORY",
    },
    {
        "code": "INVENTORY_TRANSFER",
        "name": "Transfer Inventory",
        "description": "Allows transferring inventory between locations",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_VIEW",
        "name": "View Suppliers",
        "description": "Allows viewing organization suppliers",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_CREATE",
        "name": "Create Suppliers",
        "description": "Allows creating organization suppliers",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_UPDATE",
        "name": "Update Suppliers",
        "description": "Allows updating and deactivating organization suppliers",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_VIEW",
        "name": "View Purchase Orders",
        "description": "Allows viewing purchase orders in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_CREATE",
        "name": "Create Purchase Orders",
        "description": "Allows creating purchase orders in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_RECEIVE",
        "name": "Receive Purchase Orders",
        "description": "Allows recording goods receipts in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_CANCEL",
        "name": "Cancel Purchase Orders",
        "description": "Allows cancelling unreceived purchase orders in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_UPDATE",
        "name": "Update Purchase Orders",
        "description": "Allows editing unreceived purchase orders in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_RETURN_VIEW",
        "name": "View Supplier Returns",
        "description": "Allows viewing supplier returns in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_RETURN_CREATE",
        "name": "Create Supplier Returns",
        "description": "Allows posting supplier returns in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_VIEW",
        "name": "View Suppliers",
        "description": "Allows viewing organization suppliers",
        "module": "INVENTORY",
    },
    {
        "code": "SUPPLIER_CREATE",
        "name": "Create Suppliers",
        "description": "Allows creating organization suppliers",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_VIEW",
        "name": "View Purchase Orders",
        "description": "Allows viewing purchase orders in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_CREATE",
        "name": "Create Purchase Orders",
        "description": "Allows creating purchase orders in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PURCHASE_ORDER_RECEIVE",
        "name": "Receive Purchase Orders",
        "description": "Allows recording goods receipts in authorized branches",
        "module": "INVENTORY",
    },
    {
        "code": "PRODUCT_VIEW",
        "name": "View Products",
        "description": "Allows viewing the organization product catalogue",
        "module": "PRODUCT",
    },
    {
        "code": "PRODUCT_CREATE",
        "name": "Create Products",
        "description": "Allows creating organization products and categories",
        "module": "PRODUCT",
    },
    {
        "code": "PRODUCT_SELL",
        "name": "Sell Retail Products",
        "description": "Allows selling retail products through branch POS",
        "module": "INVENTORY",
    },
    {
        "code": "PRODUCT_PRICE_MANAGE",
        "name": "Manage Branch Product Prices",
        "description": "Allows maintaining branch retail selling prices",
        "module": "INVENTORY",
    },
    {
    "code": "USER_VIEW",
    "name": "View Users",
    "description": "Allows viewing organization users",
    "module": "USER",
    },
    {
        "code": "USER_CREATE",
        "name": "Create Users",
        "description": "Allows creating organization users",
        "module": "USER",
    },
    {
        "code": "USER_UPDATE",
        "name": "Update Users",
        "description": "Allows updating organization users",
        "module": "USER",
    },
    {
        "code": "USER_STATUS_MANAGE",
        "name": "Manage User Status",
        "description": "Allows activating and deactivating organization users",
        "module": "USER",
    },
    {"code": "ROLE_VIEW", "name": "View role definitions", "description": "View role definitions", "module": "AUTHORIZATION"},
    {"code": "ROLE_MANAGE", "name": "Manage role details and status", "description": "Manage role details and status", "module": "AUTHORIZATION"},
    {"code": "ROLE_PERMISSION_MANAGE", "name": "Change role permissions", "description": "Change role permissions", "module": "AUTHORIZATION"},
    {"code": "USER_PASSWORD_RESET", "name": "Reset user passwords", "description": "Reset user passwords", "module": "USER"},
    {
        "code": "ROLE_ASSIGN",
        "name": "Assign Roles",
        "description": "Allows assigning roles to organization users",
        "module": "AUTHORIZATION",
    },
    
    {
        "code": "SERVICE_VIEW",
        "name": "View Services",
        "description": "Allows viewing service records",
        "module": "SERVICE",
    },
    {
        "code": "SERVICE_CREATE",
        "name": "Create Services",
        "description": "Allows creating service records",
        "module": "SERVICE",
    },
    {
        "code": "SERVICE_UPDATE",
        "name": "Update Services",
        "description": "Allows updating service records and status",
        "module": "SERVICE",
    },
    {
    "code": "SERVICE_PRICE_VIEW",
    "name": "View Service Prices",
    "description": "Allows viewing applicable service prices and pricing history",
    "module": "SERVICE_PRICE",
},
{
    "code": "SERVICE_PRICE_CREATE",
    "name": "Create Service Prices",
    "description": "Allows creating service prices",
    "module": "SERVICE_PRICE",
},
{
    "code": "SERVICE_PRICE_UPDATE",
    "name": "Update Service Prices",
    "description": "Allows ending service price periods",
    "module": "SERVICE_PRICE",
},



    {
        "code": "CONFIGURATION_VIEW",
        "name": "View Organisation Configuration",
        "description": "Allows viewing organisation capability configuration.",
        "module": "CONFIGURATION",
    },
    {
        "code": "CONFIGURATION_MANAGE",
        "name": "Manage Organisation Configuration",
        "description": "Allows proposing and applying organisation capability changes.",
        "module": "CONFIGURATION",
    },
    {
        "code": "BRANCH_CONFIGURATION_VIEW",
        "name": "View Branch Configuration",
        "description": "Allows viewing branch capability overrides.",
        "module": "CONFIGURATION",
    },
    {
        "code": "BRANCH_CONFIGURATION_MANAGE",
        "name": "Manage Branch Configuration",
        "description": "Allows proposing and applying branch capability overrides.",
        "module": "CONFIGURATION",
    },
    {
        "code": "CONFIGURATION_AUDIT_VIEW",
        "name": "View Organisation Configuration History",
        "description": "Allows viewing organisation configuration audit history.",
        "module": "CONFIGURATION",
    },
    {
        "code": "BRANCH_CONFIGURATION_AUDIT_VIEW",
        "name": "View Branch Configuration History",
        "description": "Allows viewing branch configuration audit history.",
        "module": "CONFIGURATION",
    },
]


from app.modules.authorization.permission_catalog import MANAGED_PERMISSION_DEFINITIONS

_existing_codes = {row["code"] for row in PERMISSIONS}
PERMISSIONS.extend({"code": code, **metadata} for code, metadata in MANAGED_PERMISSION_DEFINITIONS.items() if code not in _existing_codes)


async def seed_permissions():
    async with AsyncSessionLocal() as session:
        created = 0
        existing = 0

        for data in PERMISSIONS:
            result = await session.execute(
                select(Permission).where(
                    Permission.code == data["code"]
                )
            )

            permission = result.scalar_one_or_none()

            if permission:
                # Refresh labels while preserving deliberate platform deactivation.
                permission.name = data["name"]
                permission.description = data["description"]
                permission.module = data["module"]
                existing += 1
                print(f"UPDATED: {permission.code}")
                continue

            permission = Permission(
                code=data["code"],
                name=data["name"],
                description=data["description"],
                module=data["module"],
                status="ACTIVE",
            )

            session.add(permission)
            await session.flush()

            created += 1
            print(f"CREATED: {permission.code}")

        await session.commit()

        print()
        print(f"Permissions created: {created}")
        print(f"Permissions already existed: {existing}")
        print(f"Total permissions: {created + existing}")


if __name__ == "__main__":
    asyncio.run(seed_permissions())
