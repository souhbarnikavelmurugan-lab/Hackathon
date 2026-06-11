# Sprint Whisperer — Implementation Flow & Architecture

> **Date**: 2026-06-11 | **Project**: TIO2 – Telematics Gateway ECU Modernization  
> **Status**: Requirement Analysis Complete → Ready for Implementation

---

## 🎯 Executive Summary

**Problem**: Project managers discover sprint/project failures too late. By the time they realize the schedule is at risk, recovery options are limited.

**Solution**: Sprint Whisperer detects risk early and recommends specific, actionable recovery steps with clear impact forecasts.

**Key Insight**: The magic happens when the PM can see:
1. **What's wrong** (risk indicators, velocity metrics, spillover impact)
2. **Why it's wrong** (risk drivers: blockers, spillovers, dependencies, overloads)
3. **What to do** (ranked recommendations: descope, resolve blocker, add resource)
4. **What happens if they do it** (reforecast comparison: before/after probabilities)

---

## 📊 Data Intake & Processing Flow

```
User uploads Excel workbook
         ↓
    [PARSE PHASE]
    - Extract 7 sheets using pandas
    - Build raw Python objects
         ↓
   [VALIDATE PHASE]
    - Schema validation (column types, nulls)
    - Cross-sheet validation (referential integrity)
    - Business rules (sprint dates, resource skills match)
    - Return structured errors or ProjectState object
         ↓
   [ENRICH PHASE]
    - Identify spillover items (status = "Spillover")
    - Build dependency DAG, compute critical path
    - Calculate resource allocations & utilization
    - Aggregate blocker velocity impact
         ↓
   [SIMULATE PHASE]
    - Run 10,000 Monte Carlo iterations
    - Per iteration:
      * Sample effort variance (triangular)
      * Sample velocity variance (normal)
      * Account for spillover capacity compression
      * Apply blocker velocity reductions
    - Produce P50, P80, P95 completion dates
    - Calculate probability of on-time delivery
         ↓
   [ANALYZE PHASE]
    - Compute overall risk score (0–100)
    - Break down into 4 subscores:
      * Schedule Risk (idle path slack, critical path variance)
      * Resource Risk (overload %, underutilization %)
      * Dependency Risk (blocked tasks, circular deps)
      * Scope Risk (scope changes, planned vs actual)
    - Compute sprint-level risk heatmap
         ↓
   [RECOMMEND PHASE]
    - Generate 8 recommendation types:
      1. Add Resource
      2. Reassign Work
      3. Shift Sprint Allocation
      4. Reduce Scope / Descope Items
      5. Resolve Blocker
      6. Increase Capacity
      7. Accelerate Critical Path
      8. Mitigate Dependency
    - For each: simulate → measure impact → rank by confidence
         ↓
   [STORE & RETURN]
    - Store ProjectState, SimulationResult, RiskResult in SessionStore
    - Return API response with all results
```

---

## 🔄 Interactive Workflows After Initial Upload

### Workflow 1: Simulate a Recommendation

```
User clicks "Simulate This Recommendation" on a card
         ↓
Frontend captures recommendation parameters
(e.g., "Add 1 Senior Backend Engineer to Sprint 4–5")
         ↓
POST /api/simulate-recommendation
  {
    "recommendation_id": "REC-003",
    "override_params": {
      "additional_capacity_hrs_per_sprint": [0, 0, 120, 120, 0, ...],
      "scope_reduction_hrs": 0
    }
  }
         ↓
Backend:
  1. Load current ProjectState from SessionStore
  2. Build modified sprint capacities with overrides
  3. Run Monte Carlo simulation again with overrides
  4. Compute new forecast (P50, P80, P95)
  5. Calculate probability delta vs current result
  6. Store in store.simulated_recommendation_result
         ↓
Return to Frontend:
  {
    "before": { P50: "Feb 14", P95: "Mar 15", on_time_prob: 0.34 },
    "after":  { P50: "Jan 27", P95: "Feb 28", on_time_prob: 0.71 },
    "delta_days": -18,
    "delta_probability": +0.37,
    "confidence": "HIGH"
  }
         ↓
Frontend navigates to Reforecast Comparison Page
  - Shows baseline, current, and recommended side-by-side
  - Highlights deltas
  - Explains what changed (spillover resolved, resources added, etc.)
```

### Workflow 2: Scope Change / Descope

```
User clicks "Descope" on a work item in Scope Change page
         ↓
Frontend shows confirmation dialog:
  "Descoping WI-028 (UDS Telemetry Design) will remove 24h"
  "Probability will improve by +X%"
         ↓
User confirms
         ↓
POST /api/scope-change
  {
    "item_id": "WI-028",
    "action": "descope",
    "reason": "Low priority, push to next release"
  }
         ↓
Backend:
  1. Add item_id to store.descoped_item_ids
  2. Remove item from remaining work calculations
  3. Re-run Monte Carlo simulation
  4. Compute new forecast (P50, P80, P95)
  5. Calculate probability improvement
  6. Record in store.scope_change_log with before/after metrics
         ↓
Return to Frontend:
  {
    "item_id": "WI-028",
    "title": "UDS Telemetry Design",
    "hours_removed": 24,
    "probability_before": 0.34,
    "probability_after": 0.42,
    "probability_delta": +0.08,
    "p50_date_before": "Feb 14",
    "p50_date_after": "Feb 10"
  }
         ↓
Frontend:
  - Updates store.currentResult with new forecast
  - Shows impact banner: "Probability improved to 42%"
  - Adds entry to Scope Change Log
  - User can undo by calling POST /api/scope-change with action="restore"
```

### Workflow 3: Reforecast Comparison (Demo Closer)

```
User clicks "View Reforecast" from Command Center gauge
  OR after simulating a recommendation
         ↓
Frontend requests:
GET /api/reforecast-comparison
         ↓
Backend builds comparison across 3 scenarios:
  1. BASELINE
     - First forecast after workbook upload (locked)
     - State: all sprints active, no scope changes
     - Result: P50, P80, P95 at that time
  
  2. CURRENT
     - Latest forecast after any scope changes/updates
     - Incorporates descoped items, spillover, blockers as-is
     - Result: P50, P80, P95 now
  
  3. RECOMMENDED
     - Forecast after applying selected recommendation
     - State: with resource added / blocker resolved / scope reduced
     - Result: P50, P80, P95 post-action
         ↓
Compute deltas for each column:
  - Days delta (absolute)
  - Probability delta (percentage points)
  - Risk score delta
  - Factor breakdown: "Spillover added 3d, blocker resolution saved 5d, ..."
         ↓
Return to Frontend:
  ```json
  {
    "baseline": {
      "p50_date": "2025-02-14",
      "p80_date": "2025-02-21",
      "p95_date": "2025-03-01",
      "on_time_probability": 0.34,
      "risk_score": 72,
      "days_at_risk": 18
    },
    "current": { ... },
    "recommended": { ... },
    "scenario_names": ["If we do nothing", "Where we are now", "If we act now"],
    "recommendation_description": "Resolve Blocker BLK-001 (OEM spec release) and descope WI-028",
    "factor_breakdown": {
      "spillover_impact_days": 3.2,
      "blocker_resolution_days": -5.1,
      "scope_reduction_days": -2.0,
      "resource_addition_days": -0.5
    }
  }
  ```
         ↓
Frontend renders side-by-side columns with:
  - Green/Amber/Red color coding
  - Large delta numbers (e.g., "+8 days", "+37%")
  - Factor breakdown chart
  - Visual comparison of risk gauge
```

---

## 🧠 The Five Core Algorithms

### 1. Spillover Processor

**Input**: ProjectState (work items + actuals)  
**Output**: SpilloverReport

```
Algorithm:
  1. Find all items where status = "Spillover" (either in work items or actuals)
  2. For each spillover item:
     - Get original sprint
     - Calculate remaining hours: estimated * (1 - completion_pct)
     - Mark as "not in current sprint anymore"
  3. Add all spillover hours to next available sprint's workload
  4. Apply capacity compression (15%) to sprints receiving spillover
  5. Calculate schedule impact: total_spillover_hours / team_daily_capacity
  6. Return: {
       spillover_items: [item1, item2, ...],
       total_spillover_hours: 42.5,
       affected_sprints: {"SPR-3": 30h, "SPR-4": 12.5h},
       schedule_impact_days: 4.2,
       capacity_compression: {"SPR-3": 0.85, "SPR-4": 0.85}
     }

Why it matters for demo:
  - Makes hidden work visible
  - Shows "why we're falling behind"
  - Demonstrates system understands real-world complexity
```

### 2. Dependency Analyzer

**Input**: ProjectState (work items + dependencies)  
**Output**: DependencyReport

```
Algorithm:
  1. Build directed acyclic graph (DAG) from dependencies
  2. For each node: DFS to find critical path (longest chain)
  3. Calculate slack for each task: latest_start - earliest_start
     - Slack 0 = on critical path = high risk
  4. Find all blocked tasks: predecessors not yet done
  5. Detect impossible schedules: critical_path_length > remaining_sprints
  6. For each blocker:
     - Mark cascade of blocked tasks
     - Calculate days of delay if blocker not resolved
  
  Return: {
    critical_path_tasks: [WI-001, WI-003, WI-007, ...],
    critical_path_length_sprints: 6,
    blocked_tasks: [
      {item_id: WI-028, blocked_by: [WI-021], days_blocked: 5}
    ],
    slack_by_task: {WI-010: 2.5, WI-015: 0, ...},
    is_schedule_impossible: false
  }

Why it matters for demo:
  - Explains which tasks can't slip
  - Identifies which task completion would unlock others
  - Provides rationale for "resolve blocker" recommendations
```

### 3. Monte Carlo Simulation Engine

**Input**: ProjectState, SpilloverReport, sprint capacities  
**Output**: SimulationResult (P50, P80, P95, distribution)

```
Algorithm (per iteration):
  1. For each remaining sprint:
     a. Calculate base capacity: resource_capacity * availability
     b. Apply blocker reduction: capacity * (1 - blocker_velocity_impact)
     c. Apply spillover compression: capacity * 0.85 (if spillover present)
     d. Sample velocity variance: velocity ~ Normal(planned, std_dev=0.15*planned)
        - Clamp to [0.3, 1.5] of planned
  
  2. For each work item:
     a. Sample effort variance: effort ~ Triangular(est*0.8, est, est*1.35)
     b. Calculate work_duration: sampled_effort / available_hours_per_day
     c. Add to sprint until sprint capacity exceeded
     d. Remaining work → next sprint
  
  3. Track which sprint each item completes in
  4. Return earliest completion date for full project
  
  Repeat 10,000 times, collect completion dates
  
  Results:
    - dates_array: [date1, date2, ..., date10000]
    - P50: percentile(dates, 50)  ← median
    - P80: percentile(dates, 80)  ← 80% confidence
    - P95: percentile(dates, 95)  ← 95% confidence (safe)
    - on_time_probability: count(dates <= target_date) / 10000
    - distribution_histogram: for charting

Why it matters for demo:
  - Quantifies uncertainty in human terms (% confidence)
  - Shows range of outcomes (P50 vs P95)
  - Demonstrates variability is real, not pessimism
```

### 4. Risk Engine

**Input**: SimulationResult, ProjectState, SpilloverReport  
**Output**: RiskResult (overall + 4 subscores + sprint heatmap)

```
Algorithm:
  
  SCHEDULE RISK (35% weight):
    - Input: P80-P50 spread, blocker count, critical path slack
    - Logic: Wider spread = higher risk. Slack=0 = high risk.
    - Score: (days_late_p80 / total_duration) * 100
    - Cap: 0–100
  
  RESOURCE RISK (25% weight):
    - Input: resource utilization % by sprint
    - Logic: >100% = overload risk. <60% = waste/inflexibility risk.
    - Overload penalty: sqrt(utilization - 1.0) * 50
    - Underutilization penalty: (1.0 - utilization) * 20
    - Aggregate across sprints, normalize
    - Score: 0–100
  
  DEPENDENCY RISK (25% weight):
    - Input: blocked task count, blocked hours, critical path length
    - Logic: More blocked tasks = higher risk.
    - Score: (blocked_hours / total_hours) * 100
    - Add +15 per critical path blocker
    - Cap: 0–100
  
  SCOPE RISK (15% weight):
    - Input: scope changes, spillover items, priority distribution
    - Logic: Large descopes = scope thrashing risk. Many spillovers = chaos.
    - Score: (spillover_hours / total_hours) * 100
    - Cap: 0–100
  
  OVERALL RISK = 0.35*schedule + 0.25*resource + 0.25*dependency + 0.15*scope
  
  SPRINT-LEVEL RISK (NEW):
    For each sprint:
      - Utilization: assigned_hours / sprint_capacity
      - Blocked_tasks: count of blocked items in sprint
      - Spillover_items: count of spilled items landing here
      - Blocker_impact: sum of blocker velocity reductions
      - Sprint_risk_score = (
          40% * utilization_risk +
          30% * (blocked_count / item_count) * 100 +
          20% * (spillover_count / item_count) * 100 +
          10% * blocker_impact_pct
        )
    Return: sprint_risk_heatmap: {SPR-1: 15, SPR-2: 42, SPR-3: 78, ...}

Why it matters for demo:
  - Breaks risk into understandable components
  - Shows which sprints are the problem (sprint heatmap)
  - Gives PMs specific things to address (not just "risk is high")
```

### 5. Recommendation Engine

**Input**: ProjectState, SimulationResult, RiskResult  
**Output**: RecommendationResult (ranked list)

```
Algorithm:
  
  Generate candidates for each of 8 recommendation types:
  
  1. ADD RESOURCE
     - Identify highest-overload sprint
     - Find resource type needed (skill-based)
     - Calculate hours_gained if added: sprint_capacity * availability
     - Simulate: re-run MC with added capacity
     - Measure: probability_delta, days_saved
     - Confidence: HIGH if >5 days saved, MEDIUM if >2 days
  
  2. RESOLVE BLOCKER
     - Find highest-severity active blockers on critical path
     - For each blocker: remove from simulation, re-run MC
     - Measure: probability_delta (usually 5–15%)
     - Confidence: HIGH if on critical path
  
  3. DESCOPE ITEMS
     - Sort work items by: low_priority, high_effort
     - Find candidates: priority=Low AND status != Done AND effort > 10h
     - For each descope: remove from simulation, re-run MC
     - Measure: probability_delta, days_saved
     - Rank by delta_probability / hours_removed (efficiency)
     - Confidence: HIGH if removing one item > 3% improvement
  
  4. SHIFT SPRINT ALLOCATION
     - Find items in high-risk sprints that can move to low-risk sprints
     - Check: no dependency violations, resource available in target sprint
     - Simulate move: re-run MC
     - Measure: sprint risk reduction
     - Confidence: MEDIUM (risky to move mid-project)
  
  5. INCREASE CAPACITY / OVERTIME
     - Find critical sprint (highest risk)
     - Option: 10% overtime boost for 1–2 sprints
     - Simulate: capacity *= 1.10
     - Measure: probability delta
     - Confidence: MEDIUM (team fatigue, burnout risk)
  
  6. ACCELERATE CRITICAL PATH (parallel, reduce scope of critical items)
     - Find highest-effort item on critical path
     - Option: reduce scope by 20%, reassign to senior engineer
     - Simulate: effort * 0.8 + velocity * 1.2
     - Measure: days_saved
     - Confidence: LOW–MEDIUM (requires rework)
  
  7. REASSIGN WORK
     - Find underutilized resources
     - Find overloaded sprints
     - Match skills, simulate reassignment
     - Measure: load rebalancing impact
     - Confidence: MEDIUM (overhead from context switch)
  
  8. MITIGATE DEPENDENCY
     - Find longest dependency chain
     - Look for parallel execution opportunity
     - Simulate: reduce lag, split task
     - Measure: critical path shortening
     - Confidence: LOW (requires deep design review)
  
  RANKING:
    Sort by: (probability_delta * 100) / implementation_risk
    Risk = 1.0 (low) to 3.0 (high)
    Return top 5–10 with confidence levels
  
  Return: {
    recommendations: [
      {
        id: "REC-001",
        type: "Resolve Blocker",
        title: "Resolve BLK-001: OEM Diagnostic Spec",
        description: "Release of spec will unlock WI-021, WI-027, WI-028",
        action: "Contact Dr. Bergmann for escalation to Daimler",
        effort_to_implement: "1 day (communication)",
        expected_days_recovered: 5.2,
        probability_improvement: 0.15,
        confidence: "HIGH"
      },
      ...
    ],
    top_3_combined_impact: "If all 3 are done: +42% probability, 9 days earlier"
  }

Why it matters for demo:
  - Gives PM 3–5 concrete actions to take
  - Each has a clear impact metric
  - PM can "try" recommendations without committing
  - Sorted by confidence (high confidence first for credibility)
```

---

## 🎨 Frontend Data Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                     Global Zustand Store                        │
│  ProjectStore: {                                                │
│    projectSummary, baselineResult, currentResult,              │
│    riskResult, recommendationResult,                           │
│    simulatedRecommendationResult, reforecastComparison,        │
│    scopeChangeLog, descоpedItemIds                             │
│  }                                                              │
└─────────────────────────────────────────────────────────────────┘
         ↑                          ↑                      ↑
         │                          │                      │
    Zustand Actions          Sync with API           Update on Actions
         ↑                          ↑                      ↑
         │                          │                      │
┌────────┴──────────────────────────┴──────────────────────┘
│                     API Client (axios)
│  ├─ POST /api/upload
│  ├─ POST /api/simulate (usually auto-called after upload)
│  ├─ GET  /api/risks
│  ├─ GET  /api/recommendations
│  ├─ POST /api/simulate-recommendation
│  ├─ POST /api/scope-change
│  ├─ GET  /api/reforecast-comparison
│  └─ POST /api/demo/load (pre-load demo workbook)
└────────┬──────────────────────────┬──────────────────────┘
         │                          │
    ┌────▼────────────────────────┬─┴──────────┐
    │          Pages               │ Components │
    │  • UploadPage                │  • Layout  │
    │  • CommandCenterPage (⭐)    │  • Gauges  │
    │  • RecommendationsPage       │  • Charts  │
    │  • ReforecastPage (⭐)       │  • Cards   │
    │  • SprintRiskPage            │  • Tables  │
    │  • SimulationPage            │  • Buttons │
    │  • ScopeChangePage           │            │
    └─────────────────────────────┴────────────┘
```

---

## 📋 Implementation Sequence (8 Phases)

### Phase 1: Foundation (Backend Infrastructure)
- [ ] Directory structure + config.py
- [ ] Pydantic models (all input/output types)
- [ ] SessionStore singleton
- [ ] FastAPI app skeleton with CORS + health endpoint
- [ ] Error handling envelopes (success/error_code/message format)

**Deliverable**: Empty API that validates requests and returns 200s.

### Phase 2: Data Ingestion & Validation
- [ ] Workbook parser (pandas, all 7 sheets)
- [ ] Schema validation (column types, required fields)
- [ ] Cross-sheet validation (referential integrity)
- [ ] Build ProjectState object
- [ ] POST /api/upload endpoint

**Deliverable**: Upload a workbook, get back validation errors or ProjectState summary.

### Phase 3: Core Simulation Engine
- [ ] Spillover processor
- [ ] Dependency analyzer (DAG, critical path, blocked tasks)
- [ ] Monte Carlo engine (10k iterations, P50/P80/P95)
- [ ] Sprint capacity calculation with blockers & spillover
- [ ] POST /api/simulate endpoint

**Deliverable**: Upload workbook, get back forecast with probability gauge.

### Phase 4: Risk Analysis
- [ ] Risk subscores (Schedule, Resource, Dependency, Scope)
- [ ] Sprint-level risk heatmap
- [ ] Risk drivers (ranked, human-readable)
- [ ] GET /api/risks endpoint

**Deliverable**: Risk panel appears on command center with sprint heatmap.

### Phase 5: Recommendations & Simulation
- [ ] Rule-based recommendation engine (all 8 types)
- [ ] Recommendation ranking by confidence
- [ ] POST /api/simulate-recommendation (override-based re-run)
- [ ] GET /api/recommendations endpoint

**Deliverable**: Recommendation cards appear with "Simulate This" button.

### Phase 6: Scope Change & Persistence
- [ ] Scope change workflow (descope + restore)
- [ ] POST /api/scope-change endpoint
- [ ] Scope change log (audit trail)
- [ ] Auto re-simulation after descope

**Deliverable**: PM can descope items, see probability improve.

### Phase 7: Reforecast Comparison
- [ ] Baseline result locking (first upload)
- [ ] Scenario comparison logic (baseline vs current vs recommended)
- [ ] Factor breakdown (spillover, blocker, scope impact)
- [ ] GET /api/reforecast-comparison endpoint

**Deliverable**: Side-by-side before/after comparison view.

### Phase 8: Frontend + Demo Mode
- [ ] React pages (all 7)
- [ ] Zustand store
- [ ] Component tree (layout, charts, cards, tables)
- [ ] API client with error handling
- [ ] POST /api/demo/load + /api/demo/reset endpoints
- [ ] Color system (probability/risk → color mapping)

**Deliverable**: Fully interactive UI, demo-ready, works end-to-end.

---

## 🎬 Demo Choreography (15 seconds)

```
T+0s:  Host clicks "Load Demo"
       System pre-loads TIO2 workbook from /demo/demo_project.xlsx
       
T+2s:  Command Center appears
       - Probability gauge: 34% (red)
       - Days at risk: 18 days
       - Top recommendation shown
       - Sprint heatmap visible (Sprint 4 is dark red)
       
T+5s:  Host clicks top recommendation card
       - "Resolve Blocker BLK-001 (OEM spec) + Descope WI-028"
       
T+8s:  Host clicks "Simulate This Recommendation"
       (loading spinner for 1–2 seconds)
       Probability gauge updates to 71% (green) ✨
       
T+10s: Host clicks "View Reforecast Comparison"
       
T+13s: Reforecast page loads
       - Baseline: P50 = Feb 14 (18 days late)
       - Current: P50 = Feb 10 (14 days late)
       - Recommended: P50 = Jan 27 (2 days early) ← THE MONEY SHOT
       - Factor breakdown shown: "Blocker resolution saved 5d, descope saved 3d"
       
T+15s: Demo ends. Judge impressed. 🏆
```

---

## ✅ Success Criteria

### Code Quality
- [ ] All parameters in config.py (not hardcoded)
- [ ] Each engine module is <500 lines, single responsibility
- [ ] All functions have type hints + docstrings
- [ ] Error messages are user-friendly (no stack traces)

### Performance
- [ ] Workbook parse + validate: **< 3 seconds**
- [ ] Monte Carlo 10k iterations: **< 8 seconds**
- [ ] Full pipeline (parse → simulate → risks → recommend): **< 15 seconds**
- [ ] API response (non-MC endpoints): **< 500ms**

### Demo Fidelity
- [ ] All 15-second choreography steps execute smoothly
- [ ] Probability gauge is the hero (large, prominent, clear)
- [ ] Reforecast comparison is visually striking (before/after delta)
- [ ] No errors or spinner loops during demo

### Hackathon Judging
- [ ] Judges see the problem (34% probability = bad)
- [ ] Judges see the why (risk drivers listed)
- [ ] Judges see the solution (recommendation card)
- [ ] Judges see the impact (71% probability = good)
- [ ] Judges see the numbers (reforecast comparison)

---

## 🔑 Key Technical Decisions (V2 Rationale)

| Decision | Why Not V1 | Why V2 is Better |
|---|---|---|
| **Rule-based recs, no GPT** | GPT: latency, cost, API failure risk | Rules: instant, reliable, fully controllable |
| **3 layers, not 7** | 7 layers: more to debug, more integration points | 3 layers: fewer bugs, faster iteration |
| **Explicit spillover** | V1: spillover was implicit in simulation | V2: spillover is first-class, visible, explainable |
| **In-memory state** | V1: considered Redis | Hackathon: one project, one session; session store is enough |
| **Zustand, not Redux** | Redux: boilerplate for simple use case | Zustand: minimal, just works |
| **Monte Carlo, no ML** | ML: requires training data, black box | MC: deterministic, explainable, well-understood |

---

## 📚 Reference Data: TIO2 Project

**Project**: Telematics Gateway ECU Modernization  
**Client**: Daimler Truck  
**Duration**: Jan 20 – May 11, 2025 (~14 weeks, 14-day sprints = ~10 sprints)  
**Team**: 10+ skilled engineers (AUTOSAR, CAN, Diagnostics, BSW, Application)  
**Current Status**: Sprint 2 completed, Sprint 3 in progress  
**Key Risks**:
- BLK-001 (Critical): OEM diagnostic spec not released → blocks WI-021, WI-027, WI-028
- BLK-002 (High): Hardware bench unavailable → blocks timing validation (WI-037, WI-038, WI-040)
- Spillover: WI-006, WI-028 carried from previous sprints
- Scope changes: +8h in Sprint 1, +14h in Sprint 2 (gateway redundancy)

**Expected Output from Sprint Whisperer**:
- Forecast: P50 = Feb 10 (on-time: 34%)
- Top action: Resolve BLK-001 + Descope low-priority items
- Impact: On-time probability → 71%, P50 → Jan 27

---

## 🚀 Ready to Start Coding?

Once you've internalized this flow:

1. **Backend path**: Start with config.py + Pydantic models → parser → spillover → MC → risk → recommendations
2. **Frontend path**: Start with store + API client → pages → components
3. **Demo path**: Pre-load the demo workbook, test the 15-second choreography end-to-end

**Next step**: Let me know which component to implement first, and I'll write the code!

