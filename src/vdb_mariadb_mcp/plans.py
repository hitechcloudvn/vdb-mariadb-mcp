"""vDB MariaDB plans and order options (public order form of the customer portal).

Prices are deliberately not included: they change, see the product page. Option ids
can be verified with the User API order form or the Terraform data source
``hitechcloud_product_config``.
"""

from __future__ import annotations

from typing import Any

PRODUCT_PAGE = "https://hitechcloud.vn/vdb-mariadb/"
PORTAL = "https://my.hitechcloud.vn"
USER_API = "https://api.hitechcloud.vn/api"
USER_API_OTE = "https://ote.hitechcloud.vn/api"
TERRAFORM_PROVIDER = "https://github.com/hitechcloudvn/terraform-provider-hitechcloud"

PLANS: tuple[dict[str, Any], ...] = (
    {
        "plan": "Starter",
        "product_id": 3581,
        "instance_class": "db.ins.s-general-1x2",
        "vcpu": 1,
        "ram_gb": 2,
        "free_backup_gb": 5,
    },
    {
        "plan": "Standard",
        "product_id": 3582,
        "instance_class": "db.ins.s1-standard-4x16",
        "vcpu": 4,
        "ram_gb": 16,
        "free_backup_gb": 100,
    },
    {
        "plan": "Performance",
        "product_id": 3583,
        "instance_class": "db.ins.s1-standard-8x32",
        "vcpu": 8,
        "ram_gb": 32,
        "free_backup_gb": 100,
    },
    {
        "plan": "Enterprise",
        "product_id": 3584,
        "instance_class": "db.ins.s1-highmem-16x128",
        "vcpu": 16,
        "ram_gb": 128,
        "free_backup_gb": 150,
    },
)

#: Option variable -> human readable values, in the order of the order form.
OPTION_VALUES: dict[str, tuple[str, ...]] = {
    "region": (
        "Hà Nội – Data Center Tier III",
        "TP. Hồ Chí Minh – VNG Data Center (Tier III)",
        "TP. Hồ Chí Minh – Tân Thuận (TTEPZ)",
    ),
    "db_engine_version": ("MariaDB 11.4 LTS", "MariaDB 11.8 LTS", "MariaDB 10.11 LTS"),
    "high_availability": ("Single node", "Primary + 1 Replica (automatic failover)", "Cluster 3 node"),
    "backup_retention": ("7 days (free)", "14 days", "30 days"),
    "extra_storage_gb": ("quantity in GB (NVMe)",),
    "private_network": ("none", "private VPC connection (free)"),
    "read_replica": ("quantity",),
    "dba_service": ("none", "DBA monitoring & query tuning 4 h/month", "dedicated DBA 12 h/month"),
    "support_sla": ("Standard", "Priority", "Enterprise"),
    "allow_ips": ("text: IP allow list",),
    "db_name": ("text: initial database name",),
}

#: product_id -> option variable -> (config category id, item ids in OPTION_VALUES order).
OPTION_IDS: dict[int, dict[str, tuple[int, tuple[int, ...]]]] = {
    3581: {
        "region": (5948, (28577, 28578, 29220)),
        "db_engine_version": (5949, (28579, 41347, 28580)),
        "high_availability": (5950, (28581, 28582, 28583)),
        "backup_retention": (5951, (28584, 28585, 28586)),
        "extra_storage_gb": (5952, (28587,)),
        "private_network": (5953, (28588, 28589)),
        "read_replica": (7790, (34241,)),
        "dba_service": (7791, (34242, 34243, 34244)),
        "support_sla": (7792, (34245, 34246, 34247)),
        "allow_ips": (11453, (39867,)),
        "db_name": (11454, (39868,)),
    },
    3582: {
        "region": (5954, (28590, 28591, 29221)),
        "db_engine_version": (5955, (28592, 41348, 28593)),
        "high_availability": (5956, (28594, 28595, 28596)),
        "backup_retention": (5957, (28597, 28598, 28599)),
        "extra_storage_gb": (5958, (28600,)),
        "private_network": (5959, (28601, 28602)),
        "read_replica": (7793, (34248,)),
        "dba_service": (7794, (34249, 34250, 34251)),
        "support_sla": (7795, (34252, 34253, 34254)),
        "allow_ips": (11456, (39870,)),
        "db_name": (11457, (39871,)),
    },
    3583: {
        "region": (5960, (28603, 28604, 29222)),
        "db_engine_version": (5961, (28605, 41349, 28606)),
        "high_availability": (5962, (28607, 28608, 28609)),
        "backup_retention": (5963, (28610, 28611, 28612)),
        "extra_storage_gb": (5964, (28613,)),
        "private_network": (5965, (28614, 28615)),
        "read_replica": (7796, (34255,)),
        "dba_service": (7797, (34256, 34257, 34258)),
        "support_sla": (7798, (34259, 34260, 34261)),
        "allow_ips": (11459, (39873,)),
        "db_name": (11460, (39874,)),
    },
    3584: {
        "region": (5966, (28616, 28617, 29223)),
        "db_engine_version": (5967, (28618, 41350, 28619)),
        "high_availability": (5968, (28620, 28621, 28622)),
        "backup_retention": (5969, (28623, 28624, 28625)),
        "extra_storage_gb": (5970, (28626,)),
        "private_network": (5971, (28627, 28628)),
        "read_replica": (7799, (34262,)),
        "dba_service": (7800, (34263, 34264, 34265)),
        "support_sla": (7801, (34266, 34267, 34268)),
        "allow_ips": (11462, (39876,)),
        "db_name": (11463, (39877,)),
    },
}

OFFERED_VERSIONS = ("11.8", "11.4", "10.11")


def plans_document() -> dict[str, Any]:
    """Everything an agent needs to recommend and order a vDB MariaDB plan."""
    plans = []
    for plan in PLANS:
        ids = OPTION_IDS[plan["product_id"]]
        options = {
            name: {
                "category_id": category,
                "values": [
                    {"label": label, "item_id": item} for label, item in zip(OPTION_VALUES[name], items, strict=True)
                ],
            }
            for name, (category, items) in ids.items()
        }
        plans.append({**plan, "options": options})
    return {
        "product": "vDB MariaDB (managed MariaDB by HiTechCloud)",
        "versions": "vDB MariaDB offers MariaDB 11.8 LTS, 11.4 LTS and 10.11 LTS; MariaDB Vector needs 11.8.",
        "default_version": "MariaDB 11.4 LTS",
        "features": [
            "managed MariaDB",
            "high availability (primary + replica with automatic failover, 3-node cluster)",
            "read replicas",
            "SSL/TLS",
            "VPC isolation (private network connection)",
            "independent CPU/RAM/storage upgrades",
            "monitoring and backups handled by HiTechCloud",
        ],
        "plans": plans,
        "prices": f"Not listed here; see current prices on the product page {PRODUCT_PAGE}.",
        "how_to_order": {
            "portal": PORTAL,
            "user_api": f"POST {USER_API}/order/{{product_id}} with custom = {{category_id: item_id}} (token from the customer portal; sandbox {USER_API_OTE})",
            "terraform": f"resource hitechcloud_service ({TERRAFORM_PROVIDER}); ordering is real billing unless ote = true",
            "verify_ids": "Read the live order form with the Terraform data source hitechcloud_product_config before ordering.",
        },
    }
