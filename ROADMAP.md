# Roadmap

This roadmap captures the next research and engineering steps for improving
photo duplicate detection. The current pipeline works end-to-end, but the
iPhone library run showed important false-positive behavior that should be
handled methodically.

## Current State

The project currently supports:

- recursive image ingestion
- SHA256 exact duplicate detection
- manual pHash generation
- pHash Hamming-distance similarity
- graph connected components
- quality scoring and delete recommendations
- CSV diagnostics
- direct-edge diagnostics via `--edge-output`
- shortest edge-path explanation via `explain_path.py`
- Flask thumbnail review UI
- manual delete overrides in the UI
- experimental filename-window candidate generation via `--candidate-window`

The pipeline is read-only. It recommends deletions but does not delete files.

## Observed Issue

On an iPhone photo directory with about 3,000 images, using:

```text
phash_threshold = 18
hash_size = 8
candidate_window = 0
```

created a giant near-duplicate component:

```text
total images: 2985
near-duplicate clusters: 58
largest cluster: near_0001 with 2623 images
direct pHash edges: 9554
```

Diagnostics for `near_0001` showed:

```text
cluster_min_pair_distance: 0
cluster_max_pair_distance: 57
cluster_avg_pair_distance: 31.3838
```

This means many images inside the same connected component are not remotely
similar in pHash space. The component formed through chains of direct edges:

```text
A close to B
B close to C
C close to D
...
```

even when:

```text
A very far from Z
```

The edge-distance distribution also showed that most edges were near the loose
threshold:

```text
distance 16: 1033 edges
distance 17: 1735 edges
distance 18: 3132 edges
```

So the current all-pairs pHash graph is too permissive for a large heterogeneous
library.

## Main Failure Modes

### 1. Connected-Component Drift

Connected components are transitive. If many barely-similar edges exist, the
component can grow far beyond a meaningful duplicate group.

Evidence:

- giant `near_0001`
- high `cluster_max_pair_distance`
- high `cluster_avg_pair_distance`
- shortest-path chains linking visually unrelated images

### 2. pHash False Positives

Some clusters of size 2 contained unrelated images with direct pHash distances
near the threshold, such as 17 or 18.

In these cases the grouping code is behaving correctly according to the current
rule, but the rule itself is too weak:

```text
pHash distance <= threshold
```

### 3. Global Candidate Search

All-pairs comparison allows any two images in the entire library to become an
edge. In phone photo libraries, true near-duplicates are often local in filename
or timestamp order. Global search increases the chance of random perceptual hash
collisions becoming graph bridges.

## Current Diagnostics

The main CSV includes:

- `nearest_neighbor_path`
- `nearest_neighbor_distance`
- `distance_to_cluster_medoid`
- `distance_to_best_quality`
- `cluster_edge_count`
- `cluster_min_pair_distance`
- `cluster_max_pair_distance`
- `cluster_avg_pair_distance`
- `cluster_medoid_path`
- `cluster_best_quality_path`

The optional edge CSV includes:

```text
near_duplicate_group,left_path,right_path,phash_distance
```

Use:

```bash
.venv/bin/python main.py --input_dir /path/to/photos --phash-threshold 18 --edge-output
```

Then explain a connection:

```bash
.venv/bin/python explain_path.py --edges test_outputs/edges.csv --cluster near_0001 image_a image_b
```

## Experiments To Try

### Experiment 1: Filename-Window Candidate Generation

Already implemented:

```bash
.venv/bin/python main.py --input_dir /path/to/photos --phash-threshold 18 --candidate-window 10 --edge-output
```

Semantics:

- images are sorted by filename
- each image is compared only to the next `N` filenames
- `0` means all-pairs comparison

Why it helps:

- prevents unrelated images far apart in filename order from becoming direct
  pHash edges
- greatly reduces pair comparisons
- still allows local connected components for bursts and adjacent shots

Suggested parameter sweep:

```text
candidate_window: 0, 3, 5, 10, 20, 50
phash_threshold: 8, 10, 12, 14, 16, 18
```

Metrics to watch:

- largest cluster size
- number of clusters
- number of images clustered
- false positive clusters in validation set
- missed true duplicate pairs

Expected result:

- `candidate_window=0` will reproduce the giant component
- moderate windows should reduce drift
- too-small windows may miss real duplicates that are not adjacent by filename

Early empirical note:

```text
phash_threshold = 17
candidate_window = 4
hash_size = 8
```

looks like a strong starting configuration for the iPhone dataset. A quick
visual scan showed very few false-positive or false-negative clusters. Treat
this as the first baseline to compare against once a labeled validation set is
available.

### Experiment 2: Timestamp-Window Candidate Generation

Not implemented yet.

Idea:

- sort by EXIF timestamp when available
- fallback to filename
- compare within a local timestamp/ordering window

Potential CLI:

```bash
--candidate-sort timestamp
--candidate-window 10
```

or:

```bash
--candidate-time-window-minutes 5
```

Pros:

- more semantically meaningful than filename for true camera bursts
- can catch renamed images if EXIF is intact

Cons:

- not all images have EXIF timestamps
- screenshots, edited images, shared images, and exported images may lack or
  distort timestamps

Recommended fallback order:

```text
EXIF timestamp
numeric filename order
filesystem modified time
path string
```

### Experiment 3: Add dHash

Not implemented yet.

dHash compares adjacent pixel gradients. It captures local structure differently
from pHash.

Potential rule:

```text
edge if:
  pHash distance <= phash_threshold
  AND dHash distance <= dhash_threshold
```

Suggested sweep:

```text
phash_threshold: 10, 12, 14, 16
dhash_threshold: 6, 8, 10, 12
candidate_window: 5, 10, 20
```

Why this helps:

- unrelated images that collide under pHash may not collide under dHash
- simple to implement manually
- still explainable

Risk:

- may reduce recall for edited/cropped/resized images

### Experiment 4: Add aHash

Not implemented yet.

aHash is a simple average-brightness hash. It is weaker than pHash/dHash, but
can be useful as a cheap additional signal.

Potential use:

```text
edge if:
  pHash <= threshold
  AND dHash <= threshold
  AND aHash <= loose_threshold
```

This should be lower priority than dHash.

### Experiment 5: Color Histogram Distance

Not implemented yet.

Compute a normalized RGB or HSV color histogram and compare with a distance
metric such as:

- correlation distance
- chi-square distance
- cosine distance
- Bhattacharyya distance

Potential rule:

```text
edge if:
  pHash <= threshold
  AND dHash <= threshold
  AND color_distance <= threshold
```

Why this helps:

- prevents grouping images with similar structure but very different color
  content

Risks:

- color changes from edits/filters/night mode may reduce recall
- thresholds may be dataset-dependent

### Experiment 6: Aspect-Ratio Filter

Not implemented yet.

A cheap sanity check:

```text
aspect_ratio_delta <= threshold
```

This can reject obviously unrelated pairs before graph construction.

Suggested threshold:

```text
0.02 to 0.05
```

Need to account for orientation:

```text
min(width, height) / max(width, height)
```

rather than raw `width / height`.

### Experiment 7: Better Clustering

Potential alternatives to plain connected components:

#### Complete-Link Clustering

Every image in a cluster must be within threshold of every other image.

Pros:

- prevents drift

Cons:

- can split legitimate clusters when one pair is slightly over threshold

#### Average-Link Clustering

An image joins a cluster if its average distance to existing members is below a
threshold.

Pros:

- less brittle than complete-link
- reduces drift

Cons:

- more complex to explain
- more expensive

#### Medoid-Constrained Connected Components

Build connected components, then require every image to be within a threshold
of the cluster medoid.

Pros:

- uses current diagnostics
- easier to explain than full hierarchical clustering

Cons:

- medoid can move as cluster changes
- may still need recursive splitting

Suggested first alternative:

```text
local candidate window + connected components
```

Then add:

```text
medoid distance cap
```

only if needed.

## Validation Set Plan

The most important next step is to create a labeled validation dataset. This
will turn threshold tuning into a measurable optimization problem instead of a
manual guessing process.

### Goals

The validation set should answer:

- Which parameter combinations find true duplicates?
- Which parameter combinations avoid false positives?
- Which clustering approach avoids giant drift components?
- How much recall are we willing to trade for high precision?

For this project, prioritize precision. A false delete recommendation is worse
than missing a duplicate.

### Recommended Dataset Size

Start with:

```text
200 to 500 images
```

Then expand to:

```text
1000+ images
```

once evaluation scripts are in place.

The validation set should be large enough to include realistic failure cases,
not just obvious duplicates.

### What To Include

Include examples of:

- exact duplicates
- iPhone bursts
- near-identical shots taken seconds apart
- edited iPhone images, such as `IMG_1234` and `IMG_E1234`
- HEIC and JPEG versions of the same image
- screenshots
- downloaded/shared images without EXIF timestamps
- visually similar but unrelated images
- same location at different times
- same subject from different angles
- dark/bright exposure variants
- resized/compressed images
- images with similar backgrounds but different subjects
- non-duplicates that pHash currently groups incorrectly

The false-positive examples are especially valuable.

### Suggested Directory Layout

```text
validation/
  images/
    IMG_0001.HEIC
    IMG_0002.HEIC
    ...
  labels_pairs.csv
  labels_clusters.csv
  notes.md
```

Keep validation data out of git if it contains personal photos:

```text
validation/
```

can be added to `.gitignore`.

### Pair Labels

Start with pair labels because they are easier to reason about than full cluster
labels.

Example `labels_pairs.csv`:

```csv
left_path,right_path,is_duplicate,reason
images/IMG_0648.HEIC,images/IMG_0649.HEIC,1,burst near duplicate
images/IMG_0405.HEIC,images/IMG_4450.HEIC,0,false positive from pHash threshold 18
images/IMG_0434.HEIC,images/IMG_E0434.HEIC,1,edited version
images/IMG_0714.HEIC,images/IMG_1190.HEIC,0,visually unrelated false positive
```

Use `is_duplicate=1` for pairs that should be connected.
Use `is_duplicate=0` for pairs that should not be connected.

### Cluster Labels

Cluster labels are useful after pair-level scoring is stable.

Example `labels_clusters.csv`:

```csv
path,true_cluster_id
images/IMG_0648.HEIC,burst_001
images/IMG_0649.HEIC,burst_001
images/IMG_0650.HEIC,burst_001
images/IMG_0405.HEIC,
images/IMG_4450.HEIC,
```

Rules:

- same `true_cluster_id` means images are acceptable near-duplicates
- blank means image should not be clustered with anything in the validation set

### Labeling Guidelines

Be conservative. Mark images as duplicates only when you would be comfortable
with the tool recommending deletion of all but the best one.

Suggested labels:

```text
1 = safe duplicate / safe near-duplicate
0 = not a duplicate
```

Optional future labels:

```text
2 = related but do not delete
```

For example, two photos of the same person in the same place may be related but
not duplicates.

### Validation Metrics

#### Pair-Level Metrics

For each labeled pair:

```text
predicted_duplicate = whether the algorithm would create an edge
```

Compute:

```text
true_positive
false_positive
true_negative
false_negative
precision
recall
F1
```

Definitions:

```text
precision = true_positive / (true_positive + false_positive)
recall    = true_positive / (true_positive + false_negative)
F1        = harmonic mean of precision and recall
```

For delete workflows, optimize first for precision:

```text
target precision >= 0.98
```

then maximize recall within that constraint.

#### Cluster-Level Metrics

After graph clustering, evaluate:

- number of predicted clusters
- largest cluster size
- cluster purity
- false merge count
- split true-cluster count
- number of singleton true duplicates missed
- maximum internal pHash distance
- average internal pHash distance

Important failure:

```text
bad merge = one predicted cluster contains images from multiple true clusters
```

Bad merges are especially dangerous because they create false delete
recommendations.

### Parameter Search

Create an evaluation script:

```bash
.venv/bin/python evaluate.py --images validation/images --pair-labels validation/labels_pairs.csv
```

Candidate parameters:

```text
candidate_window: 0, 3, 5, 10, 20, 50
phash_threshold: 8, 10, 12, 14, 16, 18
hash_size: 8, 12, 16
dhash_threshold: 6, 8, 10, 12
color_distance_threshold: 0.15, 0.25, 0.35
aspect_ratio_threshold: 0.02, 0.05, 0.10
```

Start simple:

```text
candidate_window x phash_threshold
```

Do not tune all parameters at once initially.

Suggested first sweep:

```text
candidate_window: 0, 5, 10, 20
phash_threshold: 8, 10, 12, 14, 16, 18
```

Output:

```csv
candidate_window,phash_threshold,pair_precision,pair_recall,pair_f1,false_positive_pairs,false_negative_pairs,largest_cluster,cluster_count,bad_merges
```

### Train/Validation/Test Split

Do not tune and judge on the same set forever.

Suggested split:

```text
development set: used for exploration and threshold tuning
test set: untouched final sanity check
```

For a small dataset:

```text
70% development
30% test
```

Keep the test set hidden from day-to-day tuning.

### Error Analysis Workflow

For every parameter run:

1. Sort false positives by confidence or distance.
2. Inspect the worst false positives in the GUI.
3. Add representative false positives to the validation labels.
4. Re-run parameter search.
5. Track whether changes improve precision without destroying recall.

Useful outputs:

```text
false_positive_pairs.csv
false_negative_pairs.csv
bad_clusters.csv
parameter_sweep_results.csv
```

### Avoiding Data Leakage

Do not create labels only from cases already found by the current algorithm.
Also include randomly sampled non-duplicate pairs and human-selected tricky
examples.

Otherwise the validation set may overfit to today’s failure modes.

## Proposed Next Engineering Tasks

### 1. Add Evaluation Harness

Create:

```text
evaluate.py
photo_dedupe/evaluation.py
```

Inputs:

```text
--images
--pair-labels
--cluster-labels optional
--output
```

Outputs:

```text
parameter_sweep_results.csv
false_positive_pairs.csv
false_negative_pairs.csv
```

### 2. Add dHash

Implement manually in `hashing.py`.

Add report columns:

```text
dhash
dhash_nearest_neighbor_distance
```

Add CLI parameters:

```text
--dhash-threshold
--use-dhash
```

### 3. Add Candidate Sorting Modes

Current candidate window uses filename order only.

Add:

```text
--candidate-sort filename|timestamp|path
```

Potential fallback for timestamp mode:

```text
timestamp -> filename -> path
```

### 4. Add Aspect-Ratio Filter

Add a cheap pre-edge filter:

```text
--aspect-ratio-threshold 0.05
```

### 5. Add Color Histogram Distance

Add optional color histogram verification:

```text
--color-threshold 0.25
```

### 6. Add Cluster Quality Gates

Add optional cluster rejection/splitting heuristics:

```text
--max-cluster-pair-distance
--max-distance-to-medoid
```

These should be evaluated carefully because they may reduce recall.

## Recommended Next Session

The next work session should focus on validation, not more algorithm changes.

Recommended tasks:

1. Create `validation/` structure.
2. Add `validation/` to `.gitignore`.
3. Select 200-500 representative images.
4. Create `labels_pairs.csv`.
5. Implement `evaluate.py` for pair-level metrics.
6. Run first sweep:

```text
candidate_window: 0, 5, 10, 20
phash_threshold: 8, 10, 12, 14, 16, 18
```

Then use the results to decide whether local candidate windows are enough or
whether dHash/color/aspect-ratio filters are needed.
