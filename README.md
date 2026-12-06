# ENS001-Project: DSDE for the 2E-VRPLDTW (Ca1 instances)

This folder is a Python implementation of the **DSDE** algorithm (Decision Space Diversity
Enhancement constrained multi-objective hybrid Differential Evolution) from the paper:

> F. Yu, C. Li, Q. Chen, Y. Li, Y. Chen, X. Yang. *Multi-objective two-echelon
> vehicle-drone routing with load-dependent drone under pickup delivery time
> windows.* Transportation Research Part E 217 (2027) 105195.

The code was ported line by line to Python from the authors' MATLAB/PlatEMO repository:
[Yu970623/DSDE-2EVRPLDTW](https://github.com/Yu970623/DSDE-2EVRPLDTW). **Only the Ca1
instances** (12 instances) from the repository are used.

**Live app:** https://ege-szr.github.io/ENS001-Project/

## Problem (short summary)

* **1st echelon:** Trucks carry delivery parcels from depots to satellites.
* **2nd echelon:** Drones take off from a satellite, serve customers in sequence with delivery
  or pickup, and return to the satellite **nearest** to the last customer.
* **Constraints:** Hard time windows, drone capacity (10 kg), battery (550 Wh).
  The drone's power depends on its current load: `P = (W + y)^(3/2) · sqrt(g³ / (2ρζn))`.
  A drone that arrives early hovers, which also uses energy.
* **Objectives (both minimised):**
  * `f1` = activation cost = 12.5 · (truck routes) + 3.36 · (drone trips)
  * `f2` = operating cost = truck distance cost + drone energy cost

## Interface

**DSDE Routing Lab** is a browser interface that needs no installation. It is online at
https://ege-szr.github.io/ENS001-Project/ (GitHub Pages, published from the `main` branch). To open it
locally, run this in the project folder:

```bash
python app.py
```

This opens `index.html` in the browser. The algorithm runs in the browser with exactly the Python code
in the `dsde/` folder ([Pyodide](https://pyodide.org), bundled in `web/pyodide/`; no internet needed). Tabs:

The left control panel selects the instance, sets the algorithm parameters (N, evaluations, seed, θ, DE
parameters) and runs one or all three methods with live progress bars.

| Tab | Content |
|---|---|
| Problem & Data | Instance statistics, instance map, objective functions, constraints, Table 2 parameters, distance/time matrices (CSV download) |
| DSDE (paper) / DSDE+SA / DSDE+VNS | Route map and animation, truck routes, drone trips (load, energy), Pareto solutions, Pareto front, HV convergence |
| Comparison | The three methods' results from the same run side by side; the method with the highest HV is marked |
| Experiment results | Precomputed results on the 12 Ca1 instances (`web/data/results.json`) |
| About | Methods and references |

Python in the browser is about 2–3 times slower than on the desktop: on a 15-customer instance the three
methods together take about 40 seconds. Results for the 50 and 100 customer instances are in the
*Experiment results* tab. To refresh that tab's data:

```bash
python run_dsde.py -r 8
```

```bash
python web/build_results.py results
```

If the page is opened directly from a file (`file://`), the browser cannot load Python; open it with
`app.py` or through the link above.

The empty `.nojekyll` file in the project root tells GitHub Pages to publish the files as they are.
Without it, files starting with an underscore (such as `dsde/__init__.py`) are not published and the app
cannot start. Every push to `main` updates the online app within 1–2 minutes.

## Installation and running

```bash
pip install -r requirements.txt
```

```bash
python run_dsde.py
```

```bash
python run_dsde.py -i Ca1_23_15 --ls reloc
```

```bash
python run_dsde.py -i all -r 8 -w 4 -o results
```

```bash
python tests/test_dsde.py
```

| Option | Default | Description |
|---|---|---|
| `-i` | `all` | Instance names or `all` (the 12 Ca1 instances) |
| `-r` | 1 | Independent runs per instance (8 in the paper) |
| `-w` | number of CPUs | Number of parallel processes |
| `--ls` | `all` | Local search: `reloc` (original DSDE), `sa`, `vns` or `all` (all three) |
| `--N` / `--maxFE` | 20 / 2000 | Population / evaluation budget (as in the paper) |
| `--de-params` | `repo` | `repo`: CR, F, proM, disM random every generation (DSDE.m); `paper`: CR=1, F=0.5 |
| `--theta` | 0 | Parcel preparation time θ at the satellite (min). The paper's comparisons use θ=0 |
| `--fix-truck-time` | off | Fixes the repository's bug in truck arrival times (see below) |
| `--plot` | on | Route, Pareto set and HV convergence plots |

Instance names have the form `Ca1_<depots><satellites>_<customers>`: `Ca1_23_15` = 2 depots,
3 satellites, 15 customers. The data files are in `data/Ca1/` (taken from the repository's
`Instance/` folder).

### Outputs (`-o` folder)

* `<instance>_<method>_run<k>.json`: HV, time, non-dominated solutions (truck and drone routes in
  readable form, e.g. `S2 -> C5 -> C9 -> S1`), generation history
* `<instance>_<method>_run<k>_routes.png`, `_front.png`, `_hv.png`: plots (with `--plot`)
* `summary.csv` and `summary.xlsx`: mean HV per instance and method, together with the authors' HV from the repository
* `hv_comparison.png`: HV of all methods and the authors on every instance
* `matrices/<instance>_matrices.xlsx`: distance and time matrices

## DSDE+SA and DSDE+VNS

The decoder's local search step can be done in three ways; the rest of DSDE (HDE, dynamic constraint
relaxation, niche selection) is the same in all three:

| Version | Local search |
|---|---|
| DSDE | Original: relocate within the same route, stops at the first local optimum |
| DSDE+SA | Simulated annealing: accepts a worse plan with a temperature-dependent probability |
| DSDE+VNS | Variable neighbourhood search: switches to a larger move type when stuck |

SA and VNS use the same five moves (`dsde/local_search.py`): intra-route relocate, intra-route swap,
intra-route 2-opt, inter-route relocate (an emptied drone trip is removed) and inter-route swap. Both
start from the same initial plan with the same budget (30, 50 or 100 plan evaluations depending on x[8]).
The comparison rule is the same everywhere: first the total constraint violation, then f1 + f2. SA never
accepts a plan with a larger constraint violation. For the same run number all three versions use the
same initial population.

The **Comparison** sheet in `summary.xlsx` shows for every instance the HV of the three versions and the
authors, the run times, the local search gain (how many percent the local search improves the plan) and
the result of the Wilcoxon rank-sum test (against DSDE: `+` better, `-` worse, `=` no difference; needs at
least 2 runs).

## Distance and time matrices

For every instance `matrices/<instance>_matrices.xlsx` is written: nodes, distance (km = coordinate
difference / 10), truck time (60·d/30 min), drone time (60·d/10 min) and a layered time matrix
(depot/satellite arcs by truck, arcs with a customer by drone, forbidden arcs "–"). The values match the
formula-based matrix in the team's Excel file.

## Code structure and MATLAB counterparts

| Python | Repository file | Role |
|---|---|---|
| `dsde/instance.py` | `extractdata.m`, `Ca1_*_TW.m` (Setting) | CSV reading, distances, fleet, T1/T2 times |
| `dsde/decoder.py` | `aimFcn6.m`, `instert_cus.m` | Genotype → routes (priority score, cheapest insertion, route removal, local search) |
| `dsde/local_search.py` | `LS_SA.m`, `LS_VNS.m`, `ls_neighbor.m`, `ls_isBetter.m` | SA and VNS local search |
| `dsde/evaluation.py` | `insert_sat.m`, `mfirst.m`, `msecond.m`, `time_violate.m`, `cap_realtime.m` | 1st echelon construction, costs, energy, time window violation |
| `dsde/problem.py` | `Ca1_*_TW.m` (Evaluation) | Time window relaxation, elite-guided hybrid mutation (Eq. 52-53) |
| `dsde/ndsort.py` | PlatEMO `NDSort.m`, `NDSort_Mod.m` | CDP and DSDN-CDP sorting (Eq. 48-49) |
| `dsde/selection.py` | `EnvironmentalSelection_M.m`, `ArchiveUpdate.m`, `OperatorDE.m` | Environmental selection, archive, DE operator |
| `dsde/algorithm.py` | `DSDE.m` | Main loop (Algorithm 1 in the paper) |
| `dsde/metrics.py` | PlatEMO `HV.m` | Hypervolume (same normalisation as the authors' results) |
| `dsde/matrices.py` | team Excel file | Distance and time matrices |
| `dsde/webapi.py` | – | JSON interface for the browser app |

### Encoding (genotype): 10 real values in [0, 1]

* `x[0..5]`: softmax weights of 6 customer features (time window centre and width, distance to the
  nearest satellite, demand, time slack, load-energy sensitivity). The customer with the smaller score
  is inserted first.
* `x[6..7]`: phase of a small sine perturbation added to the score
* `x[8]`: local search intensity (3 / 5 / 10 rounds)

## Where the paper's components are in the code

| Paper | Code |
|---|---|
| Dynamic constraint tolerance ε (Eq. 51) | `algorithm.py`: CV below the ε threshold counts as 0 during selection |
| Dynamic relaxation of time windows (Fig. 5c) | `problem.py`: windows are widened by ±y; y reaches 0 at 80% of the budget |
| DSDN-CDP + dynamic niche radius N_R (Eq. 49-50) | `ndsort.nd_sort_mod`, `algorithm.py` (σ, switched on by stagnation detection) |
| Elite-guided / elite-attracted mutation (Eq. 52-53) | `problem.py` (`evaluate`) |
| DE mutation (Eq. 54) + polynomial mutation | `selection.operator_de` |
| Strict feasibility in the last 20% | `algorithm.py`: CDP with the original windows |

## Deliberate differences from the repository

The code follows the repository one to one. It behaves differently only in these points:

1. **Crash bug:** `All_routes2` is never defined in `aimFcn6.m`. It is defined as
   `[routes2_cell{:}]` (the intended meaning).
2. **ε never worked:** the condition `Problem.maxFE <= Tc` (2000 ≤ 80) in `DSDE.m` is never true,
   so ε always stayed 0. The paper's generation-based rule (Eq. 51) is used. Constraint values are
   not reset permanently, they only count as 0 during selection (Algorithm 1, lines 24-27).
3. **True feasibility:** In the repository solutions are evaluated with that generation's *relaxed*
   time windows and these values enter the archive. Solutions that are actually infeasible (e.g.
   f1 = 19.22 on Ca1_23_15) can therefore look "feasible". Here every solution is also evaluated with
   the **original** windows: selection uses the relaxed values, the archive/HV/reporting and the strict
   CDP in the last 20% use the original values.
4. **σ:** `floor(|μ−t|/3)` can be 0, so the paper's `max(1, |μ−t|/3)` is used.
5. **θ:** `tau_load = 5` is hard-coded in `time_violate.m` (probably left over from the sensitivity
   analysis). The paper's comparison setting θ = 0 is the default. It can be changed with `--theta`.

Behaviour kept as in the repository that is worth knowing:

* **Truck times:** `time_violate.m` / `msecond.m` hit an index error when there is more than one truck
  route, and `try/catch` sets all arrival times to 0. The satellite→satellite time is also read from the
  wrong row. By default this behaviour is kept (so results stay comparable with the repository).
  `--fix-truck-time` uses the corrected calculation.
* `c1` (drone capacity violation) is never updated in `msecond.m`, so it is always 0. Capacity is
  already checked during insertion in the decoder.
* Constraint vector `[c1, c2, c3, c4, c5]` with `c5 = c1+c2+c3+c4` (as in the repository).
* Unit costs as in the code: truck 0.1286 per distance unit (distance = coordinate/10), drone 0.001 per Wh.

## Validation

* Ca1_23_15, seed 0: HV = **0.135585**. The authors' 1st run in the repository
  (`Data/DSDE/DSDE_Ca1_23_15_TW_M2_D10_1.mat`): HV = 0.1355849205602672.
  The solution found, (f1, f2) = (25.94, 1.611), agrees with Table 6 of the paper (25.9, 1.6).
* See the table below for the other instances.

### Results (N = 20, 2000 evaluations, starting from seed 0)

HV is computed the same way as PlatEMO `HV.m` (only solutions feasible under the original time
windows). The "Repo" column is the mean of the authors' 12 runs in the `Data/DSDE` folder.

| Instance | Runs | HV mean (std) | Repo HV mean (std) | Time [s] | Non-dominated solutions (f1, f2), 1st run |
|---|---|---|---|---|---|
| Ca1_23_15 | 4 | 0.1356 (0.0000) | 0.1358 (0.0002) | 21 | (25.94, 1.611) |
| Ca1_35_15 | 4 | 0.0727 (0.0001) | 0.0728 (0.0001) | 20 | (29.30, 1.565), (32.66, 1.450) |
| Ca1_64_15 | 4 | 0.1339 (0.0022) | 0.1374 (0.0015) | 18 | (25.94, 1.810), (29.30, 1.555) |
| Ca1_23_30 | 4 | 0.2044 (0.0137) | 0.2420 (0.0144) | 72 | (36.02, 2.722), (39.38, 2.491) |
| Ca1_35_30 | 4 | 0.1821 (0.0123) | 0.1850 (0.0153) | 68 | (39.38, 2.537) |
| Ca1_64_30 | 4 | 0.2092 (0.0013) | 0.2161 (0.0094) | 49 | (36.02, 2.831), (39.38, 2.606), (42.74, 2.498) |
| Ca1_35_50 | 1 | 0.1923 | 0.2055 (0.0105) | 95 | |

The 15-customer instances are almost identical to the repository. With 30 and 50 customers the HV is
somewhat lower; the clearest difference is on Ca1_23_30. Likely causes: the differences above
(especially point 3: the repository also keeps solutions that are only "feasible" under the relaxed
windows) and not knowing which code version/θ produced the repository's results. The 100-customer
instances were not run in this table; based on decoding time, a run takes about 10-12 minutes.
