from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.assets.models import Asset, AssetCategory
from apps.employees.models import Employee
from apps.licenses.forms import LicenseAssignmentForm
from apps.licenses.models import License, LicenseAssignment, LicenseRenewal


class Command(BaseCommand):
    """Generate sample test data for the ELRS application."""

    help = "Generate sample accounts, employees, assets, licenses and license assignments."

    def add_arguments(self, parser):
        """Register command-line arguments."""

        parser.add_argument(
            "--reset",
            action="store_true",
            help="Remove existing application data before generating new data.",
        )

        parser.add_argument(
            "--noinput",
            action="store_true",
            help="Skip the reset confirmation prompt.",
        )

    def handle(self, *args, **options):
        """Execute the test data generation command."""

        if options["reset"]:
            if not options["noinput"]:
                confirmation = input(
                    "This will delete existing users (except superusers), employees, "
                    "assets, categories, licenses, assignments and renewal history. "
                    "Continue? [y/n]: "
                )

                if confirmation.lower() != "y":
                    self.stdout.write(
                        self.style.WARNING("Operation cancelled.")
                    )
                    return

        with transaction.atomic():
            if options["reset"]:
                self.reset_data()
            self.create_users()
            self.create_employees()
            asset_categories = self.create_asset_categories()
            self.create_assets(asset_categories)
            self.create_licenses()

        self.stdout.write(
            self.style.SUCCESS("Test data generation completed successfully.")
        )

    def reset_data(self):
        """Remove existing application data while preserving superuser accounts."""

        with transaction.atomic():
            License.objects.all().delete()
            Asset.objects.all().delete()

            while AssetCategory.objects.exists():
                leaf_categories = AssetCategory.objects.filter(children__isnull=True)

                if not leaf_categories.exists():
                    raise RuntimeError(
                        "Unable to delete asset categories. "
                        "The category hierarchy may contain a cycle."
                    )

                leaf_categories.delete()

            Employee.objects.all().delete()
            User.objects.filter(is_superuser=False).delete()

        self.stdout.write(
            self.style.SUCCESS(
                "Existing application data has been removed. "
                "Superuser accounts have been preserved."
            )
        )

    def create_users(self):
        """Create sample user accounts for testing."""

        default_password = "TestPassword123!"

        users_data = [
            {
                "username": "admin01",
                "first_name": "James",
                "last_name": "Wilson",
                "email": "james.wilson@example.com",
                "role": User.Role.ADMIN,
                "is_active": True,
                "must_change_password": False,
            },
            {
                "username": "admin02",
                "first_name": "Olivia",
                "last_name": "Taylor",
                "email": "olivia.taylor@example.com",
                "role": User.Role.ADMIN,
                "is_active": True,
                "must_change_password": True,
            },
            {
                "username": "manager01",
                "first_name": "Robert",
                "last_name": "Brown",
                "email": "robert.brown@example.com",
                "role": User.Role.IT_MANAGER,
                "is_active": True,
                "must_change_password": False,
            },
            {
                "username": "manager02",
                "first_name": "Emily",
                "last_name": "Davis",
                "email": "emily.davis@example.com",
                "role": User.Role.IT_MANAGER,
                "is_active": True,
                "must_change_password": True,
            },
            {
                "username": "manager03",
                "first_name": "Daniel",
                "last_name": "Miller",
                "email": "daniel.miller@example.com",
                "role": User.Role.IT_MANAGER,
                "is_active": False,
                "must_change_password": False,
            },
        ]

        for index in range(1, 13):
            users_data.append({
                "username": f"employee{index:02d}",
                "first_name": f"Employee{index}",
                "last_name": "Sample",
                "email": f"employee{index:02d}@example.com",
                "role": User.Role.EMPLOYEE,
                "is_active": index not in (5, 10),
                "must_change_password": index in (3, 7, 11),
            })

        for user_data in users_data:
            must_change_password = user_data["must_change_password"]

            User.objects.create_user(
                password=default_password,
                temporary_password=(
                    default_password if must_change_password else ""
                ),
                **user_data,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {len(users_data)} sample user accounts."
            )
        )

    def create_employees(self):
        """Create sample employee profiles and link selected user accounts."""

        departments = [
            "IT",
            "Human Resources",
            "Finance",
            "Marketing",
            "Sales",
            "Operations",
        ]

        positions = [
            "Software Developer",
            "System Administrator",
            "IT Support Specialist",
            "HR Specialist",
            "Accountant",
            "Marketing Specialist",
            "Sales Representative",
            "Project Manager",
            "Business Analyst",
            "Operations Coordinator",
        ]

        employee_users = User.objects.filter(
            username__startswith="employee",
            role=User.Role.EMPLOYEE,
        ).order_by("username")

        managers = list(User.objects.filter(
            username__in=["manager01", "manager02"], role=User.Role.IT_MANAGER, is_active=True,
        ).order_by("username"))
        for index, user in enumerate(employee_users):
            Employee.objects.create(
                user=user,
                it_manager=managers[index % len(managers)],
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
                phone=f"+48 500 {index + 1:03d} {index + 1:03d}",
                department=departments[index % len(departments)],
                position=positions[index % len(positions)],
                employment_date=date(
                    2020 + (index % 5),
                    (index % 12) + 1,
                    (index % 27) + 1,
                ),
                is_active=index not in (4, 10),
            )

        independent_employees = [
            ("William", "Anderson"),
            ("Sophia", "Thomas"),
            ("Benjamin", "Jackson"),
            ("Isabella", "White"),
            ("Lucas", "Harris"),
            ("Mia", "Martin"),
            ("Henry", "Thompson"),
            ("Charlotte", "Garcia"),
            ("Alexander", "Martinez"),
            ("Amelia", "Robinson"),
            ("Ethan", "Clark"),
            ("Harper", "Rodriguez"),
            ("Matthew", "Lewis"),
        ]

        for index, (first_name, last_name) in enumerate(
                independent_employees
        ):
            Employee.objects.create(
                user=None,
                it_manager=managers[index % len(managers)] if index < 11 else None,
                first_name=first_name,
                last_name=last_name,
                email=f"{first_name.lower()}.{last_name.lower()}@example.com",
                phone=f"+48 600 {index + 1:03d} {index + 1:03d}",
                department=departments[index % len(departments)],
                position=positions[index % len(positions)],
                employment_date=date(
                    2019 + (index % 6),
                    (index % 12) + 1,
                    (index % 27) + 1,
                ),
                is_active=index not in (3, 8),
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Created 25 employee profiles: "
                f"{employee_users.count()} linked and "
                f"{len(independent_employees)} independent."
            )
        )

    def create_asset_categories(self):
        """Create coded equipment categories including three server subcategories."""

        categories_data = {
            "Computers": [
                "Laptops",
                "Desktop Computers",
                "Servers",
            ],
            "Peripherals": [
                "Monitors",
                "Keyboards and Mice",
            ],
            "Networking": [
                "Routers",
                "Switches",
            ],
            "Mobile Devices": [
                "Smartphones",
                "Tablets",
            ],
            "Printers": [
                "Laser Printers",
                "Multifunction Printers",
            ],
            "Storage Devices": [
                "External Drives",
                "Network Storage",
            ],
        }

        leaf_categories = []
        server_types = ("Rack Servers", "Tower Servers", "Blade Servers")

        for parent_name, children_names in categories_data.items():
            parent = AssetCategory.objects.create(
                name=parent_name,
                code=parent_name.upper().replace(" ", "_"),
                description=f"Main category for {parent_name.lower()}.",
            )

            for child_name in children_names:
                child = AssetCategory.objects.create(
                    name=child_name,
                    code=child_name.upper().replace(" ", "_"),
                    parent=parent,
                    description=f"Equipment category: {child_name}.",
                )

                if child.code == AssetCategory.SERVER_CODE:
                    for server_type in server_types:
                        leaf_categories.append(AssetCategory.objects.create(
                            name=server_type,
                            code=server_type.upper().replace(" ", "_"),
                            parent=child,
                        ))
                else:
                    leaf_categories.append(child)

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {len(categories_data)} root categories and {len(leaf_categories)} leaf categories."
            )
        )

        return leaf_categories

    def create_assets(self, categories):
        """Create sample IT assets assigned to leaf categories."""

        assets_data = [
            ("Dell", "Latitude 5540", "Laptops"),
            ("HP", "EliteBook 840 G10", "Laptops"),
            ("Lenovo", "ThinkPad T14", "Laptops"),
            ("Apple", "MacBook Air M3", "Laptops"),
            ("ASUS", "ExpertBook B5", "Laptops"),
            ("Dell", "OptiPlex 7010", "Desktop Computers"),
            ("HP", "ProDesk 600 G6", "Desktop Computers"),
            ("Lenovo", "ThinkCentre M90q", "Desktop Computers"),
            ("Dell", "UltraSharp U2723QE", "Monitors"),
            ("LG", "27UP850", "Monitors"),
            ("Samsung", "S27C390", "Monitors"),
            ("HP", "E24 G5", "Monitors"),
            ("Logitech", "MX Keys", "Keyboards and Mice"),
            ("Logitech", "MX Master 3S", "Keyboards and Mice"),
            ("Microsoft", "Bluetooth Desktop", "Keyboards and Mice"),
            ("TP-Link", "Archer AX55", "Routers"),
            ("ASUS", "RT-AX86U", "Routers"),
            ("Cisco", "RV340", "Routers"),
            ("Cisco", "CBS350-24T-4G", "Switches"),
            ("TP-Link", "TL-SG3428", "Switches"),
            ("Ubiquiti", "UniFi Switch 24", "Switches"),
            ("Apple", "iPhone 15", "Smartphones"),
            ("Samsung", "Galaxy S24", "Smartphones"),
            ("Google", "Pixel 8", "Smartphones"),
            ("Apple", "iPad Air", "Tablets"),
            ("Samsung", "Galaxy Tab S9", "Tablets"),
            ("Lenovo", "Tab P12", "Tablets"),
            ("Brother", "HL-L5210DN", "Laser Printers"),
            ("HP", "LaserJet Pro 4002", "Laser Printers"),
            ("Canon", "i-SENSYS LBP246dw", "Laser Printers"),
            ("Brother", "MFC-L8690CDW", "Multifunction Printers"),
            ("HP", "Color LaserJet Pro MFP", "Multifunction Printers"),
            ("Canon", "i-SENSYS MF754Cdw", "Multifunction Printers"),
            ("Western Digital", "My Passport 2TB", "External Drives"),
            ("Seagate", "Expansion 4TB", "External Drives"),
            ("Samsung", "T7 Shield 1TB", "External Drives"),
            ("Synology", "DS224+", "Network Storage"),
            ("QNAP", "TS-233", "Network Storage"),
            ("Synology", "DS923+", "Network Storage"),
            ("Western Digital", "My Cloud EX2 Ultra", "Network Storage"),
            ("Dell", "PowerEdge R350", "Rack Servers"),
            ("HPE", "ProLiant ML350", "Tower Servers"),
            ("Lenovo", "Flex System x240", "Blade Servers"),
        ]

        cores_by_model = {
            "Latitude 5540": 10, "EliteBook 840 G10": 12, "ThinkPad T14": 8,
            "MacBook Air M3": 8, "ExpertBook B5": 8, "OptiPlex 7010": 6,
            "ProDesk 600 G6": 6, "ThinkCentre M90q": 8,
            "PowerEdge R350": 8, "ProLiant ML350": 12, "Flex System x240": 16,
        }

        category_mapping = {
            category.name: category
            for category in categories
        }

        statuses = [
            Asset.Status.ACTIVE,
            Asset.Status.ACTIVE,
            Asset.Status.ACTIVE,
            Asset.Status.ACTIVE,
            Asset.Status.ACTIVE,
            Asset.Status.ACTIVE,
            Asset.Status.ACTIVE,
            Asset.Status.MAINTENANCE,
            Asset.Status.MAINTENANCE,
            Asset.Status.MAINTENANCE,
            Asset.Status.RETIRED,
            Asset.Status.RETIRED,
            Asset.Status.LOST,
        ]

        server_ids = AssetCategory.server_category_ids()
        # Keep a few warranties visible in the dashboard's rolling 30-day window.
        warranty_examples = {"EliteBook 840 G10": 3, "ThinkPad T14": 7, "OptiPlex 7010": 21}
        today = timezone.localdate()
        for index, (manufacturer, model, category_name) in enumerate(assets_data):
            purchase_date = (
                date(2020, 1, 1) + timedelta(days=index * 45)
                if index % 7 != 0
                else None
            )

            warranty_end_date = (
                purchase_date + timedelta(days=365 * 3)
                if purchase_date and index % 4 != 0
                else None
            )
            if model in warranty_examples:
                warranty_end_date = today + timedelta(days=warranty_examples[model])
                purchase_date = warranty_end_date - timedelta(days=365 * 3)

            purchase_price = (
                Decimal(500 + index * 125)
                if index % 6 != 0
                else None
            )

            Asset.objects.create(
                asset_tag=f"ELRS-{index + 1:04d}",
                category=category_mapping[category_name],
                core_count=cores_by_model.get(model),
                manufacturer=manufacturer,
                model=model,
                serial_number=(
                    f"SN-ELRS-{index + 1:05d}"
                    if index % 8 != 0
                    else None
                ),
                purchase_date=purchase_date,
                purchase_price=purchase_price,
                warranty_end_date=warranty_end_date,
                status=(
                    Asset.Status.ACTIVE if category_mapping[category_name].pk in server_ids
                    else statuses[index % len(statuses)]
                ),
                description=(
                    f"{manufacturer} {model} assigned to the company."
                    if index % 3 != 0
                    else ""
                ),
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {len(assets_data)} sample assets."
            )
        )

    def create_licenses(self):
        """Create a varied license inventory and allocate units using the application form."""
        today = timezone.localdate()
        kind = License.LicenseType
        period = License.ValidityPeriod
        employees = dict(Employee.objects.filter(
            user__username__in=[f"employee{i:02d}" for i in range(1, 13)],
            user__is_active=True, is_active=True,
        ).values_list("user__username", "pk"))
        equipment = dict(Asset.objects.filter(
            status=Asset.Status.ACTIVE, asset_tag__startswith="ELRS-",
        ).values_list("asset_tag", "pk"))

        samples = [
            ("Microsoft 365 Business Standard", "Microsoft", kind.PER_USER, period.ANNUAL_SUBSCRIPTION,
             12, -300, 65, {"employees": [1, 2, 3, 4, 6, 7, 8, 9]}),
            ("PyCharm Pro", "JetBrains", kind.PER_USER, period.ANNUAL_SUBSCRIPTION,
             2, -358, 7, {"employees": [1, 7]}),
            ("Adobe Photoshop", "Adobe", kind.PER_USER, period.MONTHLY_SUBSCRIPTION,
             4, -14, 16, {"employees": [4]}),
            ("Power BI Pro", "Microsoft", kind.PER_USER, period.MONTHLY_SUBSCRIPTION,
             3, -29, 1, {"employees": [3, 9]}),
            ("ChatGPT Business", "OpenAI", kind.PER_USER, period.MONTHLY_SUBSCRIPTION,
             5, -12, 18, {"employees": [1, 2, 6]}),
            ("ESET Endpoint Security", "ESET", kind.PER_DEVICE, period.ANNUAL_SUBSCRIPTION,
             10, -180, 185, {"assets": [1, 2, 3, 4, 5, 6, 7]}),
            ("Acrobat Pro Trial", "Adobe", kind.PER_DEVICE, period.TRIAL,
             2, -4, 3, {"assets": [2]}),
            ("Server Backup", "Example Systems", kind.PER_SERVER, period.ANNUAL_SUBSCRIPTION,
             3, -60, 305, {"assets": [41, 42]}),
            ("Server Monitoring", "Example Systems", kind.PER_SERVER, period.TRIAL,
             1, -6, 8, {"assets": [43]}),
            ("SQL Server Standard", "Microsoft", kind.PER_CORE, period.PERPETUAL,
             24, -120, None, {"assets": [41, 42]}),
            ("Compute Engine", "Example Systems", kind.PER_CORE, period.MULTI_YEAR_SUBSCRIPTION,
             16, -100, 630, {"assets": [43]}),
            ("Analysis Studio", "Example Analytics", kind.CONCURRENT, period.ANNUAL_SUBSCRIPTION,
             3, -90, 275, {"employees": [3, 6]}),
            ("CAD Studio", "Example Engineering", kind.FLOATING, period.PERPETUAL,
             4, -480, None, {"employees": [1, 2], "assets": [6]}),
            ("Branch Security", "Example Networks", kind.SITE_LICENSE, period.MULTI_YEAR_SUBSCRIPTION,
             3, -90, 640, {"offices": ["Warsaw HQ", "Krakow Office"]}),
            ("Company Intranet", "Example Systems", kind.ENTERPRISE, period.ANNUAL_SUBSCRIPTION,
             1, -270, 95, {"offices": ["ELRS Demo"]}),
            ("Windows 11 Pro", "Microsoft", kind.OEM, period.PERPETUAL,
             6, -365, None, {"assets": [1, 2, 3, 5, 6, 7]}),
            ("Office LTSC Professional Plus", "Microsoft", kind.VOLUME_LICENSE, period.PERPETUAL,
             10, -200, None, {"assets": [1, 2, 6, 7]}),
            ("PDF Editor", "Example Systems", kind.VOLUME_LICENSE, period.ANNUAL_SUBSCRIPTION,
             8, -350, 15, {"employees": [4, 8], "assets": [5]}),
            ("Visio Plan 2", "Microsoft", kind.PER_USER, period.ANNUAL_SUBSCRIPTION,
             5, -30, 335, {}),
            ("Design Studio Trial", "Example Design", kind.PER_USER, period.TRIAL,
             2, -45, -15, {}),
            ("Legacy Antivirus", "Example Security", kind.PER_DEVICE, period.ANNUAL_SUBSCRIPTION,
             10, -400, -35, {}),
            ("Project Planner", "Example Systems", kind.PER_USER, period.ANNUAL_SUBSCRIPTION,
             6, 14, 379, {}),
        ]

        history = {
            "Microsoft 365 Business Standard": [6, 8],
            "PyCharm Pro": [1],
            "ESET Endpoint Security": [8],
        }
        admin = User.objects.get(username="admin01")
        created = []
        for name, vendor, license_type, validity, limit, start, end, targets in samples:
            terms = history.get(name, [])
            original_purchase = today + timedelta(days=start - 365 * len(terms))
            final_expiration = today + timedelta(days=end) if end is not None else None
            license = License(
                name=name, vendor=vendor, license_type=license_type, validity_period=validity,
                seat_limit=terms[0] if terms else limit, purchase_date=original_purchase,
                expiration_date=original_purchase + timedelta(days=365) if terms else final_expiration,
            )
            license.full_clean()
            license.save()
            created.append(license.pk)
            action = LicenseRenewal.ActionType
            for index in range(1, len(terms) + 1):
                renewed = original_purchase + timedelta(days=365 * index)
                next_limit = terms[index] if index < len(terms) else limit
                if name == "Microsoft 365 Business Standard" and index == len(terms):
                    next_limit = 10
                renewal = LicenseRenewal(
                    renewal_date=renewed,
                    new_expiration_date=renewed + timedelta(days=372 if name == "ESET Endpoint Security" else 365),
                    new_seat_limit=next_limit, new_validity_period=validity,
                    notes="Annual renewal with an increased seat limit.",
                ).apply(license, admin)
            if name == "Microsoft 365 Business Standard":
                LicenseRenewal(
                    action_type=action.LIMIT_CHANGE, renewal_date=today - timedelta(days=30),
                    new_expiration_date=final_expiration, new_seat_limit=limit, new_validity_period=validity,
                    notes="Added two seats for new employees.",
                ).apply(license, admin)
            elif name == "ESET Endpoint Security":
                LicenseRenewal(
                    action_type=action.CORRECTION, original_renewal=renewal, renewal_date=today - timedelta(days=179),
                    new_expiration_date=final_expiration, new_seat_limit=limit, new_validity_period=validity,
                    notes="Corrected the end date to match the vendor confirmation.",
                ).apply(license, admin)
            elif name == "Legacy Antivirus":
                renewal = LicenseRenewal(
                    renewal_date=today - timedelta(days=38), new_expiration_date=final_expiration + timedelta(days=365),
                    new_seat_limit=12, new_validity_period=validity,
                ).apply(license, admin)
                LicenseRenewal(
                    action_type=action.CANCELLATION, original_renewal=renewal, renewal_date=today - timedelta(days=37),
                    new_expiration_date=final_expiration, new_seat_limit=limit, new_validity_period=validity,
                    notes="Renewal was entered for the wrong product.",
                ).apply(license, admin)
            if not targets:
                continue

            if "offices" in targets:
                selections = [{"office": office} for office in targets["offices"]]
            else:
                selections = [{
                    "employees": [employees[f"employee{i:02d}"] for i in targets.get("employees", [])],
                    "assets": [equipment[f"ELRS-{i:04d}"] for i in targets.get("assets", [])],
                }]
            for selection in selections:
                form = LicenseAssignmentForm(license, selection)
                if not form.is_valid():
                    raise CommandError(f"Cannot assign {name}: {form.errors.as_text()}")
                form.save()

        count = LicenseAssignment.objects.filter(license_id__in=created).count()
        self.stdout.write(self.style.SUCCESS(
            f"Created {len(created)} sample licenses, {count} assignments "
            f"and {LicenseRenewal.objects.filter(license_id__in=created).count()} license history entries."
        ))
