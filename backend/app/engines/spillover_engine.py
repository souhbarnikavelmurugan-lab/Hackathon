"""
Spillover Analysis Engine

Predicts work items likely to carry over to next sprint.
"""

from typing import Dict, List, Tuple
from pydantic import BaseModel
import statistics

from app.domain.models import ProjectState, WorkItemStatus


class SpilloverAnalysis(BaseModel):
    """Spillover analysis results."""
    
    # Per-item spillover probability
    spillover_probability: Dict[str, float]  # item_id -> probability (0.0-1.0)
    
    # Per-sprint predictions
    predicted_spillover_by_sprint: Dict[int, float]  # sprint_num -> expected spillover count
    
    # Confidence intervals
    spillover_confidence_intervals: Dict[int, Tuple[float, float]]  # sprint_num -> (lower, upper)
    
    # High-risk items
    high_spillover_risk_items: List[str]  # Items with spillover probability > 0.6
    
    # Historical patterns
    historical_carryover_rate: float
    historical_carryover_std_dev: float
    
    # Capacity constraints
    sprint_utilization_pct: Dict[int, float]  # sprint_num -> % of capacity used by planned items


class SpilloverAnalysisEngine:
    """Analyzes spillover risk using effort, velocity, and historical data."""
    
    def __init__(self, project_state: ProjectState):
        self.project_state = project_state
        self.work_items = project_state.work_items
        self.sprints = {s.sprint_number: s for s in project_state.sprints}
        self.actuals = project_state.actuals
        
        # Velocity variance configuration
        self.velocity_std_dev_factor = 0.15  # 15% std dev of velocity
    
    def analyze(self) -> SpilloverAnalysis:
        """Analyze spillover risk for all work items."""
        
        # Get historical velocity stats
        actual_velocities = [a.actual_effort_hrs for a in self.actuals if a.actual_effort_hrs > 0]
        hist_carryover = [a.carryover_count for a in self.actuals]
        
        hist_carryover_rate = sum(hist_carryover) / len(hist_carryover) if hist_carryover else 0.0
        hist_carryover_std_dev = self._std_dev(hist_carryover) if len(hist_carryover) > 1 else 0.0
        
        # Compute per-item spillover probability
        spillover_prob = self._compute_item_spillover_probability()
        
        # Compute per-sprint predictions
        sprint_spillover = self._predict_sprint_spillover(actual_velocities)
        
        # Confidence intervals (using historical variance)
        confidence_intervals = self._compute_confidence_intervals(actual_velocities, sprint_spillover)
        
        # Categorize high-risk items
        high_risk = sorted(
            [item_id for item_id, prob in spillover_prob.items() if prob > 0.6]
        )
        
        # Sprint utilization
        sprint_util = self._compute_sprint_utilization()
        
        return SpilloverAnalysis(
            spillover_probability=spillover_prob,
            predicted_spillover_by_sprint=sprint_spillover,
            spillover_confidence_intervals=confidence_intervals,
            high_spillover_risk_items=high_risk,
            historical_carryover_rate=hist_carryover_rate,
            historical_carryover_std_dev=hist_carryover_std_dev,
            sprint_utilization_pct=sprint_util,
        )
    
    def _compute_item_spillover_probability(self) -> Dict[str, float]:
        """Compute spillover probability for each work item."""
        probabilities = {}
        
        # Group items by assigned sprint
        items_by_sprint = {}
        for item in self.work_items:
            sprint_num = self._get_sprint_number(item.assigned_sprint)
            if sprint_num not in items_by_sprint:
                items_by_sprint[sprint_num] = []
            items_by_sprint[sprint_num].append(item)
        
        # Compute probability per item
        for sprint_num, items in items_by_sprint.items():
            sprint = self.sprints.get(sprint_num)
            if not sprint:
                continue
            
            available_capacity = sprint.planned_velocity_hrs
            
            # Filter to in-progress or not-started items (may spill)
            spillover_candidates = [
                i for i in items
                if i.status in (WorkItemStatus.IN_PROGRESS, WorkItemStatus.NOT_STARTED)
            ]
            
            # Sort by difficulty (effort * complexity heuristic)
            spillover_candidates.sort(
                key=lambda x: x.remaining_effort_hrs,
                reverse=True  # Hardest items first
            )
            
            # Compute capacity fill
            cumulative_effort = 0.0
            for item in spillover_candidates:
                cumulative_effort += item.remaining_effort_hrs
                
                # Probability that this item doesn't fit
                # = P(total effort > available capacity)
                # Use normal distribution approximation
                excess_effort = cumulative_effort - available_capacity
                variance = (available_capacity * self.velocity_std_dev_factor) ** 2
                std_dev = variance ** 0.5
                
                # Z-score
                if std_dev > 0:
                    z_score = excess_effort / std_dev
                    # Convert to probability (CDF of standard normal)
                    prob = self._normal_cdf(z_score)
                else:
                    prob = 1.0 if excess_effort > 0 else 0.0
                
                probabilities[item.item_id] = max(0.0, min(1.0, prob))
        
        return probabilities
    
    def _predict_sprint_spillover(self, actual_velocities: List[float]) -> Dict[int, float]:
        """Predict spillover count per sprint."""
        predictions = {}
        
        # Get average actual velocity
        avg_velocity = sum(actual_velocities) / len(actual_velocities) if actual_velocities else 100.0
        
        for sprint_num, sprint in self.sprints.items():
            # Group items assigned to this sprint
            sprint_items = [
                i for i in self.work_items
                if self._get_sprint_number(i.assigned_sprint) == sprint_num
            ]
            
            # Filter to in-progress or not-started
            spillover_candidates = [
                i for i in sprint_items
                if i.status in (WorkItemStatus.IN_PROGRESS, WorkItemStatus.NOT_STARTED)
            ]
            
            # Calculate total effort
            total_effort = sum(i.remaining_effort_hrs for i in spillover_candidates)
            
            # Compare to planned velocity with variance
            avg_actual_velocity = min(sprint.planned_velocity_hrs, avg_velocity)
            velocity_variance = avg_actual_velocity * self.velocity_std_dev_factor
            
            # Estimated spillover items (rough heuristic: items beyond capacity)
            expected_spillover = max(0.0, (total_effort - avg_actual_velocity) / 20.0)  # ~20h per item avg
            
            predictions[sprint_num] = expected_spillover
        
        return predictions
    
    def _compute_confidence_intervals(
        self, 
        actual_velocities: List[float], 
        sprint_spillover: Dict[int, float]
    ) -> Dict[int, Tuple[float, float]]:
        """Compute 95% confidence intervals for spillover predictions."""
        intervals = {}
        
        # Compute velocity std dev
        velocity_std_dev = self._std_dev(actual_velocities) if len(actual_velocities) > 1 else 0.0
        
        for sprint_num, predicted in sprint_spillover.items():
            # Standard error (using z=1.96 for 95% confidence)
            z_score = 1.96
            margin_of_error = z_score * velocity_std_dev / 5.0  # Divide by sqrt(25) as rough estimate
            
            lower = max(0.0, predicted - margin_of_error)
            upper = predicted + margin_of_error
            
            intervals[sprint_num] = (lower, upper)
        
        return intervals
    
    def _compute_sprint_utilization(self) -> Dict[int, float]:
        """Compute % of planned capacity used by assigned items per sprint."""
        utilization = {}
        
        for sprint_num, sprint in self.sprints.items():
            # Get all items assigned to this sprint
            sprint_items = [
                i for i in self.work_items
                if self._get_sprint_number(i.assigned_sprint) == sprint_num
            ]
            
            # Sum effort of all items (completed + in-progress + not-started)
            total_effort = sum(i.current_estimate_hrs for i in sprint_items)
            
            # Compute utilization
            planned_capacity = sprint.planned_velocity_hrs
            if planned_capacity > 0:
                pct = (total_effort / planned_capacity) * 100.0
                utilization[sprint_num] = min(100.0, pct)  # Cap at 100%
            else:
                utilization[sprint_num] = 0.0
        
        return utilization
    
    @staticmethod
    def _get_sprint_number(sprint_name: str) -> int:
        """Extract sprint number from sprint name (e.g., 'Sprint 5' -> 5)."""
        try:
            parts = sprint_name.split()
            return int(parts[-1])
        except (ValueError, IndexError):
            return 0
    
    @staticmethod
    def _std_dev(values: List[float]) -> float:
        """Compute standard deviation of values."""
        if len(values) < 2:
            return 0.0
        return statistics.stdev(values)
    
    @staticmethod
    def _normal_cdf(z: float) -> float:
        """Approximate CDF of standard normal distribution."""
        # Using Abramowitz and Stegun approximation
        a1 = 0.254829592
        a2 = -0.284496736
        a3 = 1.421413741
        a4 = -1.453152027
        a5 = 1.061405429
        p = 0.3275911
        
        sign = 1 if z >= 0 else -1
        z = abs(z) / (2 ** 0.5)
        
        t = 1.0 / (1.0 + p * z)
        t_approx = (
            a1 * t + a2 * t ** 2 + a3 * t ** 3 + a4 * t ** 4 + a5 * t ** 5
        )
        
        cdf = 0.5 + 0.5 * sign * (1.0 - t_approx * (2.71828 ** (-z ** 2)) / (3.14159 ** 0.5))
        return cdf
