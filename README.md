# ENS001 Project - DSDE for the 2E-VRPLDTW

ENS001 course project. We implemented the DSDE algorithm from this paper in Python:

F. Yu, C. Li, Q. Chen, Y. Li, Y. Chen, X. Yang. Multi-objective two-echelon vehicle-drone routing with
load-dependent drone under pickup delivery time windows. Transportation Research Part E 217 (2027) 105195.

We started from the authors' MATLAB code (https://github.com/Yu970623/DSDE-2EVRPLDTW) and rewrote it in
Python. All 240 instances from the repository are included (groups Ca, Cb, Cc and Cd, 5 sets each,
12 instances per set). On top of DSDE we added two versions where the local search step
is done with simulated annealing (DSDE+SA) and variable neighbourhood search (DSDE+VNS).

Web app: https://ege-szr.github.io/ENS001-Project/

## The problem

Trucks bring parcels from the depots to satellites. Drones start from a satellite, visit some customers
(delivery or pickup) and fly back to the satellite closest to the last customer. Every customer has a time
window. Drone capacity is 10 kg and the battery is 550 Wh. The drone power depends on the load it carries,
P = (W + y)^(3/2) * g^3 / sqrt(2 rho zeta n), about 17.01 * (W + y)^(3/2), and waiting in the air also uses energy.

There are two objectives, both are costs in $ and both are minimised:

- f1, fixed cost = 12.5 * (number of truck routes) + 3.36 * (number of drone trips)
- f2, operating cost = 0.1286 * (truck km) + 0.001 * (drone Wh)

Like the paper (Section 3.2.1) we do not add the two costs together, because f1 (25 to 100 $) is much
larger than f2 (1 to 8 $) and the sum would almost only count vehicles. The solver returns a set of
Pareto solutions, and as in the paper (Section 5.2.1, Table 7) we compare the methods by the hypervolume
(HV) of this set in the (f1, f2) cost space: higher HV means lower fixed cost, lower operating cost, or
both. A run without a feasible solution counts as HV = 0. The total cost f1 + f2 of the cheapest Pareto
solution is only shown as a secondary indicator.

## How to run

Install the packages:

```bash
pip install -r requirements.txt
```

Run everything (240 instances, DSDE / DSDE+SA / DSDE+VNS, 8 runs each, as in the paper). This is also what the Run button in
VS Code does. It takes long (about 30 hours on 4 CPUs, the 100 customer instances are the slow ones), so for a
quick run use one set or fewer runs:

```bash
python run_dsde.py
```

Some other examples:

```bash
python run_dsde.py -i Ca1
```

```bash
python run_dsde.py -i Ca1_23_15 --ls reloc
```

```bash
python run_dsde.py -i all -r 2 -o results
```

Tests:

```bash
python tests/test_dsde.py
```

Options of run_dsde.py:

| Option | Default | Meaning |
|---|---|---|
| `-i` | `all` | `all`, a set like `Ca1` or `Cb3`, or instance names like `Cd2_35_50` |
| `-r` | 8 | runs per instance, as in the paper |
| `--start-run` | 1 | number of the first run, `-r 1 --start-run 2` adds only run 2 |
| `--resume` | off | skips runs whose json file is already in the output folder |
| `--summary-only` | off | does not run anything, only rebuilds the summary from the json files |
| `-w` | number of CPUs | parallel processes |
| `--ls` | `all` | `reloc` (original DSDE), `sa`, `vns` or `all` |
| `--N`, `--maxFE` | 20, 2000 | population size and evaluations, same as the paper |
| `--de-params` | `repo` | `repo` = random CR, F every generation like DSDE.m, `paper` = CR 1, F 0.5 |
| `--theta` | 0 | parcel preparation time at the satellite (min) |
| `--fix-truck-time` | off | fixes the truck arrival time bug in the original code (see below) |
| `--plot` | on | saves route, Pareto, HV and cost plots |

Instance names look like `Ca1_23_15`: set Ca1, 2 depots, 3 satellites, 15 customers. The data is in
`data/<set>/`. The MATLAB problem files of all sets are the same, only the csv file changes. The authors'
results (`Data/DSDE/*.mat`) exist only for the Ca sets, they are in `data/authors_hv.csv`. For Cb, Cc
and Cd there is no authors' HV to compare with.

Outputs (in `results/` by default):

- `summary.xlsx` and `summary.csv`: for every method the HV (mean, std, best; no feasible solution = 0),
  the feasible rate, avg f1 and avg f2 (mean over all solutions of the Pareto set in each run, like
  Avg(Obj1, Obj2) in Tables 5 and 10 of the paper), best f1 and best f2 (lowest value in the Pareto set),
  all averaged over the runs with a feasible solution, the total cost as a secondary value,
  and the authors' HV (also with no feasible = 0). The Comparison sheet marks the method with the
  highest HV. The HV test sheet has the paired Wilcoxon signed-rank test against DSDE over the instances
- `hv_comparison_<set>.png`: HV bar chart for each set
- `cost_comparison_<set>.png`: total cost bar chart for each set (secondary)
- `<instance>_<method>_run<k>.json` and the png plots for each run
- `matrices/<instance>_matrices.xlsx`: distance and time matrices

The summary is built from all the json files in the output folder. So if a long run stops, start it
again with `--resume` and it continues where it stopped:

```bash
python run_dsde.py -i Cc1 --resume -o results
```

## Web app

The app shows the instance, runs the three methods and draws the routes, Pareto front and HV curve, and compares the methods by HV. It
uses Pyodide, so the same Python code from `dsde/` runs inside the browser. You can open it from the link
above, or locally with:

```bash
python app.py
```

Do not open `index.html` by double clicking, the browser cannot load Python from a file. The
`.nojekyll` file is needed for GitHub Pages, otherwise `dsde/__init__.py` is not published.

The Experiment results tab reads `web/data/results.json`. It has all 240 instances (Ca, Cb, Cc and
Cd), the three methods and 8 runs each, as in the paper. With the highest mean HV, DSDE+SA wins on
113 instances, DSDE on 60 and DSDE+VNS on 57, and 10 are ties. The feasible rates are 99.4 % (DSDE+SA),
99.2 % (DSDE) and 98.9 % (DSDE+VNS).

We test over the instances: for every instance we take the mean HV of the 8 runs, and compare each
method with DSDE using the paired Wilcoxon signed-rank test (5% level), on all 240 instances and on
each group of 60. On all 240 instances DSDE+SA is significantly better than DSDE (145 better, 88 worse,
7 ties, p < 0.001). It is also better on Ca (p = 0.002), Cb (p = 0.001) and Cd (p < 0.001), but worse
on Cc (p = 0.005). DSDE+VNS shows no significant difference from DSDE on all instances (p = 0.97) and
on Ca, Cb and Cd, but it is worse on Cc (p = 0.040).

To rebuild it from a new experiment (it accepts several result folders, or a folder with one subfolder
per set):

```bash
python web/build_results.py results
```

To add more sets and keep the ones that are already there, run them and use `--append`:

```bash
python run_dsde.py -i Cb3 Cb4 Cb5 -o results_more
```

```bash
python web/build_results.py --append results_more
```

Python in the browser is slower than on the computer, so the 15 and 30 customer instances are the ones
that make sense to run live. A 15 customer instance takes about 40 seconds for all three methods.

## SA and VNS

Only the local search inside the decoder changes, the rest of DSDE is the same.

- DSDE: moves a customer inside the same route and stops at the first improvement (original code)
- DSDE+SA: simulated annealing, can accept a worse plan with some probability depending on the temperature
- DSDE+VNS: tries small moves first and goes to bigger moves when it gets stuck

SA and VNS use the same 5 moves (`dsde/local_search.py`): relocate and swap inside a route, 2-opt inside
a route, move a customer to another drone, swap between two drones. They get the same budget (30, 50 or
100 evaluations depending on x[8]). A plan is better if it has less constraint violation, and if that is
equal, a smaller f1 + f2. With the same run number all three methods start from the same population, so
the comparison is fair.

## Matrices

For each instance we write four matrices:

- distance (km, coordinate difference / 10), for every pair of nodes
- truck time (60*d/30 min), only on truck arcs: depot - satellite and satellite - satellite
- drone time (60*d/10 min), only on drone arcs: satellite - customer and customer - customer
- a combined matrix with both, where every other arc (depot - depot, depot - customer) is "-"

Arcs a vehicle cannot use are "-", so there is no drone time between a depot and a satellite and no truck
time between a satellite and a customer. Where a value exists it is the same as in our Excel file with
formulas.

## Files

| File | From the MATLAB code | What it does |
|---|---|---|
| `dsde/instance.py` | `extractdata.m`, `C*_TW.m` | reads the csv, distances, fleet |
| `dsde/decoder.py` | `aimFcn6.m`, `instert_cus.m` | turns the 10 numbers into routes |
| `dsde/local_search.py` | `LS_SA.m`, `LS_VNS.m`, `ls_neighbor.m`, `ls_isBetter.m` | SA and VNS |
| `dsde/evaluation.py` | `insert_sat.m`, `mfirst.m`, `msecond.m`, `time_violate.m`, `cap_realtime.m` | costs, energy, time windows |
| `dsde/problem.py` | `C*_TW.m` | window relaxation, elite guided mutation |
| `dsde/ndsort.py` | `NDSort.m`, `NDSort_Mod.m` | CDP and DSDN-CDP sorting |
| `dsde/selection.py` | `EnvironmentalSelection_M.m`, `ArchiveUpdate.m`, `OperatorDE.m` | selection, archive, DE |
| `dsde/algorithm.py` | `DSDE.m` | main loop |
| `dsde/metrics.py` | `HV.m` | hypervolume |
| `dsde/matrices.py` | our Excel file | distance and time matrices |
| `dsde/webapi.py` | | used by the web app |

A solution is 10 numbers between 0 and 1. x[0..5] are the weights of 6 customer features (time window
centre and width, distance to nearest satellite, demand, slack, load-energy effect), x[6..7] add a small
sine noise to the score and x[8] decides how much local search is done.

## Differences from the MATLAB code

We tried to keep it the same as the authors' code. A few things had to be changed:

1. `All_routes2` is not defined in `aimFcn6.m` and the code crashes there. We used `[routes2_cell{:}]`.
2. In `DSDE.m` the condition `Problem.maxFE <= Tc` is never true (2000 <= 80), so epsilon was always 0.
   We used the rule from the paper (Eq. 51).
3. The original code checks the archive with the relaxed time windows, so some solutions that break the
   real windows look feasible (for example f1 = 19.22 on Ca1_23_15). We also evaluate every solution with
   the original windows and use those values for the archive and HV.
4. `floor(|mu - t| / 3)` can be 0, we used `max(1, |mu - t| / 3)` like the paper.
5. `tau_load = 5` is fixed in `time_violate.m`. The paper compares with theta = 0, so our default is 0.

Things we left the same as the original:

- With more than one truck route `time_violate.m` / `msecond.m` get an index error and the try/catch sets
  all truck times to 0. We kept this so the results can be compared, `--fix-truck-time` turns on the fixed
  version.
- `c1` (drone capacity violation) is always 0 because it is never updated in `msecond.m`. Capacity is
  already checked in the decoder.

## Results

Ca1_23_15 with seed 0 gives HV = 0.135585. The first run of the authors
(`Data/DSDE/DSDE_Ca1_23_15_TW_M2_D10_1.mat`) has HV = 0.1355849205602672, and the solution
(25.94, 1.611) matches Table 6 of the paper (25.9, 1.6).

DSDE only, N = 20, 2000 evaluations. "Repo" is the mean of the authors' 12 runs.

| Instance | Runs | HV mean (std) | Repo HV mean (std) | Time [s] |
|---|---|---|---|---|
| Ca1_23_15 | 4 | 0.1356 (0.0000) | 0.1358 (0.0002) | 21 |
| Ca1_35_15 | 4 | 0.0727 (0.0001) | 0.0728 (0.0001) | 20 |
| Ca1_64_15 | 4 | 0.1339 (0.0022) | 0.1374 (0.0015) | 18 |
| Ca1_23_30 | 4 | 0.2044 (0.0137) | 0.2420 (0.0144) | 72 |
| Ca1_35_30 | 4 | 0.1821 (0.0123) | 0.1850 (0.0153) | 68 |
| Ca1_64_30 | 4 | 0.2092 (0.0013) | 0.2161 (0.0094) | 49 |
| Ca1_35_50 | 1 | 0.1923 | 0.2055 (0.0105) | 95 |

The 15 customer instances are almost the same as the authors. For 30 and 50 customers our HV is a bit
lower, mostly on Ca1_23_30. We think the main reason is point 3 above, because the original code also keeps
solutions that are only feasible with the relaxed windows. The results of all three methods for the
precomputed sets are in the Experiment results tab of the web app.
