# Explaining Vigil in an interview

## One sign-in, end to end

Follow the sample in [API.md](API.md). The handler reads a JSON object. The store rejects unknown fields and checks each value before writing. The model compares Anika's observation to her fixed reference profile.

| Feature | Reference | Observation | Input | Contribution to log-odds |
| --- | --- | --- | ---: | ---: |
| Device | Windows | Windows | 0 | 0 |
| Country | India | Brazil | 1 | +3.326 |
| Hour | 14 UTC | 00 UTC | 1 | +2.302 |
| Recent failures | Capped at 6 | 5 | 5/6 | +2.932 |

Add the intercept of −6.193 to the three contributions. The sum is about 2.367. Applying the sigmoid, `100 / (1 + exp(-2.367))`, produces a risk score of approximately 91.43. This exceeds the selected threshold of 22, so the event enters the flagged queue.

Hours wrap around midnight. The shorter distance between 23 and 01 is two hours. A distance of six hours or more activates the unusual-hour feature. The device feature compares platform names and cannot distinguish two physical devices using the same platform.

## Why train a model?

The simple rule uses only the number of previous failures. Logistic regression can combine several weak signals. We can also inspect every weight. Starting with zero weights, each mini-batch adjusts the parameters in the direction that lowers log loss. The L2 penalty shrinks large weights. The intercept is exempt. Read `fit()` alongside `probability()` to connect the update to the score.

Labels come from the simulation. This makes Vigil a supervised binary classification project. The reference profiles are supplied before all three data periods. A production experiment would need real, consented observations, a history-only way to learn each profile and independent labels. All three periods share the same population and generator, so this experiment cannot measure generalization to new populations or changing behavior.

## Why 22?

The validation set decides which integer threshold maximizes F1, the harmonic mean of precision and recall. Higher thresholds win ties. In the test week, 46 of 59 alerts are actual simulated anomalies and 46 of 54 anomalies are detected. The threshold explorer uses the test week for illustration only. Choosing a new threshold from this display would require another untouched evaluation period for an unbiased result.

## Two examples the model gets wrong

In **All events**, search the ID and select its exact row. Synthetic labels are omitted from the review API, so a reviewer does not see the expected answer while deciding.

- **EV-10 is a false alarm.** The user signs in from the usual country and platform, but at an unusual time after six failures. The synthetic label is ordinary. A score of 40.80 pushes it into the queue.
- **EV-73 is missed.** A simulated anomaly looks like the usual routine with only one failure. The model gives it 0.37. The four available features provide little evidence to distinguish it from a routine event.

## What happens when two reviewers click at once?

Both clients might have version 0. SQLite serializes the write transactions. The first writes version 1 and its audit entry together. The second reads the new version and receives HTTP 409. The concurrent test checks that exactly one write survives. The local UI is single-user, but two tabs can still create this conflict.

## Design limits and possible improvements

The API sends the entire small dataset to the browser, which filters it and paginates seven rows at a time. At larger scale, move filters and cursor pagination into SQL and compute summary counts separately. For model changes, use a new database path so the stored report and scores remain consistent. If a new feature is added, update both scoring paths and keep the all-event parity test.

A useful personal experiment is to change the relative cost of a missed anomaly versus a false alarm and choose a cutoff on validation data. Write down that choice before looking at the test week. Record which errors changed and whether the review workload remains manageable.
