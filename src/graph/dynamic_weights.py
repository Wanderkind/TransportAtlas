import time
import logging
from typing import Dict, List, Any
from rapidfuzz import process, fuzz

logger = logging.getLogger(__name__)

class DynamicWeightManager:
    def __init__(self, static_graph, database_edges: List[str] = None):
        self.static_graph = static_graph
        self.live_disruptions: Dict[str, Dict[str, Any]] = {}
        
        # Setup Route Resolver
        self.database_edges = database_edges or []
        self.edge_lookup = {
            self._simplify_string(edge): edge for edge in self.database_edges
        }
        self.search_pool = list(self.edge_lookup.keys())

    def get_edge_weight(self, edge_id: str, current_time: float = None) -> float:
        if current_time is None:
            current_time = time.time()
            
        base_weight = self.static_graph.get_weight(edge_id)
        
        if edge_id in self.live_disruptions:
            disruption = self.live_disruptions[edge_id]
            
            if current_time > disruption["expires_at"]:
                logger.info(f"[TTL EXPIRED] Edge {edge_id} reverted to base weight.")
                del self.live_disruptions[edge_id]
                return base_weight
                
            status = disruption.get("status", "").lower()
            if status in ["cancelled", "suspended", "closed", "halted"]:
                return float('inf')
                
            return base_weight + disruption.get("delay_minutes", 0)
            
        return base_weight

    def sync_disruptions(self, fetched_data: List[Dict[str, Any]], agency_name: str, default_ttl_seconds: int = 7200):
        current_time = time.time()
        new_overlay_keys = set()

        for item in fetched_data:
            edge_ids = self._resolve_route_to_edges(item["route"], item["agency"])
            
            for edge_id in edge_ids:
                delay_minutes = item.get("delay_minutes", 30) 
                self.live_disruptions[edge_id] = {
                    "agency": item["agency"],
                    "status": item["status"],
                    "delay_minutes": delay_minutes,
                    "expires_at": current_time + default_ttl_seconds
                }
                new_overlay_keys.add(edge_id)
                logger.info(f"[OVERLAY ADDED] {item['agency']} - Edge {edge_id} set to {item['status']}.")

        keys_to_delete = []
        for edge_id, data in self.live_disruptions.items():
            if data["agency"] == agency_name and edge_id not in new_overlay_keys:
                keys_to_delete.append(edge_id)

        for key in keys_to_delete:
            logger.info(f"[ACTIVE REVERT] Edge {key} cleared. Agency {agency_name} no longer reporting delay.")
            del self.live_disruptions[key]

    def _simplify_string(self, text: str) -> str:
        return text.lower().replace("_", "").replace("-", "").replace(" ", "")

    def _resolve_route_to_edges(self, route_name: str, agency: str, threshold: float = 75.0) -> List[str]:
        target_string = self._simplify_string(f"{agency}{route_name}")
        matches = process.extract(
            query=target_string,
            choices=self.search_pool,
            scorer=fuzz.token_set_ratio,
            limit=5
        )
        
        resolved_edges = []
        for match_tuple in matches:
            matched_simplified_string, score, _ = match_tuple
            if score >= threshold:
                exact_edge_id = self.edge_lookup[matched_simplified_string]
                resolved_edges.append(exact_edge_id)
            else:
                break
        return resolved_edges
