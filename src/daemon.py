import os
import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from pydantic import ValidationError

from ingestion.grok_client import fetch_transit_disruptions
from ingestion.schemas import DisruptionResponse
from graph.dynamic_weights import DynamicWeightManager

class MockStaticGraph:
    def get_weight(self, edge_id: str) -> float:
        return 60.0

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

AGENCIES_TO_MONITOR = ["VR", "Elron", "TallinkSilja"]
static_graph = MockStaticGraph()
weight_manager = DynamicWeightManager(static_graph)

def disruption_sync_job():
    logger.info("Starting scheduled Grok OSINT fetch...")
    raw_data = fetch_transit_disruptions(AGENCIES_TO_MONITOR)
    
    try:
        validated_response = DisruptionResponse(**raw_data)
    except ValidationError as e:
        logger.error(f"Grok returned invalid JSON schema. Aborting this cycle.\n{e}")
        return 
        
    disruptions_by_agency = {agency: [] for agency in AGENCIES_TO_MONITOR}
    for item in validated_response.disruptions:
        if item.agency in disruptions_by_agency:
            disruptions_by_agency[item.agency].append(item.model_dump())

    for agency, disruptions in disruptions_by_agency.items():
        logger.info(f"Syncing {len(disruptions)} active delays for {agency}...")
        weight_manager.sync_disruptions(
            fetched_data=disruptions,
            agency_name=agency,
            default_ttl_seconds=7200
        )
    logger.info("Sync complete. Graph overlay updated.")

if __name__ == "__main__":
    if not os.environ.get("XAI_API_KEY"):
        logger.error("FATAL: XAI_API_KEY environment variable is not set.")
        exit(1)

    scheduler = BlockingScheduler()
    scheduler.add_job(disruption_sync_job, 'interval', minutes=10, max_instances=1, coalesce=True)
    
    logger.info("Starting TransportAtlas OSINT Daemon. Press Ctrl+C to exit.")
    try:
        disruption_sync_job() 
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down daemon gracefully...")
