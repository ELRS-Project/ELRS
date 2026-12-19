from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.employees.models import Employee
from apps.assets.models import Asset, AssetCategory
from decimal import Decimal
from datetime import date, timedelta

from apps.assets.models import Asset, AssetCategory

class Command(BaseCommand):
    """Generate sample test data for the ELRS application."""

    help = "Generate sample test data for Accounts, Employees and Assets."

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
                    "This will delete existing application data. "
                    "Continue? [y/n]: "
                )

                if confirmation.lower() != "y":
                    self.stdout.write(
                        self.style.WARNING("Operation cancelled.")
                    )
                    return

            self.reset_data()

        self.create_users()
        self.create_employees()

        asset_categories = self.create_asset_categories()
        self.create_assets(asset_categories)

        self.stdout.write(
            self.style.SUCCESS("Test data generation completed successfully.")
        )

    def reset_data(self):
        """Remove existing application data while preserving superuser accounts."""

        with transaction.atomic():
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

        for index, user in enumerate(employee_users):
            Employee.objects.create(
                user=user,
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
        """Create sample asset categories with a two-level hierarchy."""

        categories_data = {
            "Computers": [
                "Laptops",
                "Desktop Computers",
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

        for parent_name, children_names in categories_data.items():
            parent = AssetCategory.objects.create(
                name=parent_name,
                description=f"Main category for {parent_name.lower()}.",
            )

            for child_name in children_names:
                child = AssetCategory.objects.create(
                    name=child_name,
                    parent=parent,
                    description=f"Equipment category: {child_name}.",
                )

                leaf_categories.append(child)

        self.stdout.write(
            self.style.SUCCESS(
                f"Created 6 root categories and {len(leaf_categories)} subcategories."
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
        ]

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

            purchase_price = (
                Decimal(500 + index * 125)
                if index % 6 != 0
                else None
            )

            Asset.objects.create(
                asset_tag=f"ELRS-{index + 1:04d}",
                category=category_mapping[category_name],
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
                status=statuses[index % len(statuses)],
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