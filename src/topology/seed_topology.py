"""Seed Neo4j with a toy multi-tenant Private-5G topology.

This is intentionally small but demonstrates:
- Enterprise -> Site
- Site -> Devices (Core/Switch/Radio/CPE/Firewall)
- Device -> Interface
- Physical adjacency between interfaces
- Site -> NFs (AMF/SMF/UPF)
- Service depends on NFs and (optionally) firewall policy
"""

from src.topology.neo4j_client import driver
from src.core.logging import logger

CONSTRAINTS = [
    "CREATE CONSTRAINT enterprise_id IF NOT EXISTS FOR (e:Enterprise) REQUIRE e.enterprise_id IS UNIQUE",
    "CREATE CONSTRAINT site_id IF NOT EXISTS FOR (s:Site) REQUIRE s.site_id IS UNIQUE",
    "CREATE CONSTRAINT device_ci IF NOT EXISTS FOR (d:Device) REQUIRE d.ci_id IS UNIQUE",
    "CREATE CONSTRAINT iface_ci IF NOT EXISTS FOR (i:Interface) REQUIRE i.ci_id IS UNIQUE",
    "CREATE CONSTRAINT nf_ci IF NOT EXISTS FOR (n:NF) REQUIRE n.ci_id IS UNIQUE",
    "CREATE CONSTRAINT service_id IF NOT EXISTS FOR (sv:Service) REQUIRE sv.service_id IS UNIQUE",
]

SEED = """
MERGE (e:Enterprise {enterprise_id:$enterprise_id})
SET e.name=$enterprise_name
MERGE (s:Site {site_id:$site_id})
SET s.name=$site_name
MERGE (e)-[:HAS_SITE]->(s)

WITH s
// Devices
MERGE (core:Device {ci_id:$core_ci}) SET core.device_role="Core", core.hostname=$core_host
MERGE (sw:Device   {ci_id:$sw_ci})   SET sw.device_role="Switch", sw.hostname=$sw_host
MERGE (fw:Device   {ci_id:$fw_ci})   SET fw.device_role="Firewall", fw.hostname=$fw_host
MERGE (gnb:Device  {ci_id:$gnb_ci})  SET gnb.device_role="Radio", gnb.hostname=$gnb_host
MERGE (cpe:Device  {ci_id:$cpe_ci})  SET cpe.device_role="CPE", cpe.serial=$cpe_serial

MERGE (s)-[:HAS_DEVICE]->(core)
MERGE (s)-[:HAS_DEVICE]->(sw)
MERGE (s)-[:HAS_DEVICE]->(fw)
MERGE (s)-[:HAS_DEVICE]->(gnb)
MERGE (s)-[:HAS_DEVICE]->(cpe)

// Interfaces
MERGE (core_i:Interface {ci_id:$core_i}) SET core_i.ifName="n3"
MERGE (sw_i1:Interface  {ci_id:$sw_i1})  SET sw_i1.ifName="lag-25"
MERGE (fw_i:Interface   {ci_id:$fw_i})   SET fw_i.ifName="eth1/1"
MERGE (gnb_i:Interface  {ci_id:$gnb_i})  SET gnb_i.ifName="eth0"
MERGE (cpe_i:Interface  {ci_id:$cpe_i})  SET cpe_i.ifName="wwan0"

MERGE (core)-[:HAS_INTERFACE]->(core_i)
MERGE (sw)-[:HAS_INTERFACE]->(sw_i1)
MERGE (fw)-[:HAS_INTERFACE]->(fw_i)
MERGE (gnb)-[:HAS_INTERFACE]->(gnb_i)
MERGE (cpe)-[:HAS_INTERFACE]->(cpe_i)

// Physical adjacency (toy)
MERGE (core_i)-[:CONNECTED_TO]->(sw_i1)
MERGE (sw_i1)-[:CONNECTED_TO]->(fw_i)
MERGE (gnb_i)-[:CONNECTED_TO]->(sw_i1)
MERGE (cpe_i)-[:CONNECTED_TO]->(gnb_i)

// NFs
MERGE (amf:NF {ci_id:$amf_ci}) SET amf.nf_type="amf", amf.hostname=$amf_host, amf.instance=$amf_instance
MERGE (smf:NF {ci_id:$smf_ci}) SET smf.nf_type="smf", smf.hostname=$smf_host, smf.instance=$smf_instance
MERGE (upf:NF {ci_id:$upf_ci}) SET upf.nf_type="upf", upf.hostname=$upf_host, upf.instance=$upf_instance

MERGE (s)-[:HAS_NF]->(amf)
MERGE (s)-[:HAS_NF]->(smf)
MERGE (s)-[:HAS_NF]->(upf)
MERGE (core)-[:HOSTS]->(amf)
MERGE (core)-[:HOSTS]->(smf)
MERGE (core)-[:HOSTS]->(upf)

// Service
MERGE (svc:Service {service_id:$svc_id})
SET svc.name=$svc_name, svc.dnn=$dnn, svc.snssai=$snssai
MERGE (svc)-[:DEPENDS_ON]->(amf)
MERGE (svc)-[:DEPENDS_ON]->(smf)
MERGE (svc)-[:DEPENDS_ON]->(upf)
"""

TENANTS = [
    {
        "enterprise_id":"ENT_TCS","enterprise_name":"TCS","site_id":"SITE_BLR_01","site_name":"Bangalore",
        "core_ci":"CORE:SITE_BLR_01:CORE-01","core_host":"blr-core-01",
        "sw_ci":"SW:SITE_BLR_01-RTR-01","sw_host":"blr-sw-01",
        "fw_ci":"FW:SITE_BLR_01-FW-01","fw_host":"blr-fw-01",
        "gnb_ci":"GNB:SITE_BLR_01-GNB-07","gnb_host":"blr-gnb-07",
        "cpe_ci":"CPE:BLD1234567","cpe_serial":"BLD1234567",
        "core_i":"IF:CORE:SITE_BLR_01:n3","sw_i1":"IF:SW:SITE_BLR_01:lag-25","fw_i":"IF:FW:SITE_BLR_01:eth1/1",
        "gnb_i":"IF:GNB:SITE_BLR_01:eth0","cpe_i":"IF:CPE:BLD1234567:wwan0",
        "amf_ci":"NF:amf:amf-0","amf_host":"amf-0","amf_instance":"10.10.10.11:9090",
        "smf_ci":"NF:smf:smf-0","smf_host":"smf-0","smf_instance":"10.10.10.12:9090",
        "upf_ci":"NF:upf:upf-0","upf_host":"upf-0","upf_instance":"10.10.10.23:9090",
        "svc_id":"SVC:ENT_TCS:SITE_BLR_01:SLICE-A","svc_name":"TCS Slice A","dnn":"private5g","snssai":"1-010203"
    }
]


def main():
    """Seed Neo4j with topology data."""
    logger.info("Starting Neo4j topology seeding...")
    try:
        with driver() as d:
            with d.session() as sess:
                # Create constraints
                for c in CONSTRAINTS:
                    try:
                        sess.run(c)
                        logger.debug(f"Created constraint: {c[:50]}...")
                    except Exception as e:
                        logger.warning(f"Constraint may already exist: {e}")
                
                # Seed topology data
                for t in TENANTS:
                    sess.run(SEED, **t)
                    logger.debug(f"Seeded tenant: {t['enterprise_id']} / {t['site_id']}")
        
        logger.info("Neo4j seeded with toy topology successfully!")
    except Exception as e:
        logger.error(f"Error seeding Neo4j: {e}")
        raise


if __name__ == "__main__":
    main()

