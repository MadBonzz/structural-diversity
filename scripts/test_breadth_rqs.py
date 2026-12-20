"""Offline checks. No live scores or provider calls are used here."""
import csv
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import breadth_detector as d
import breadth_rqs as rq
import breadth_rq_report as report

np = d.np
PANEL = {"structure": ["s"], "style": ["t"]}


def synthetic():
    groups = {}
    for i in range(10):
        works = []
        for j in range(5):
            human = {"s": (str(j),), "t": ("always",)}
            machine = {"s": ("constant",), "t": ("always",)}
            works.append((f"{i}_{j}", {"human": human, "groq": machine, "cohere": machine.copy()}))
        groups["English", str(i), "blog" if i < 5 else "literary"] = works
    return groups


class DetectionTests(unittest.TestCase):
    def test_layout_and_matched_tasks(self):
        data = synthetic()
        coverage, fold = d.layout(data)
        self.assertFalse(coverage[10]["supported"])
        self.assertEqual(sorted(fold.values()), sorted(list(range(5)) * 2))
        authors = sorted(fold)
        _, indices, bags = d.collections(data, authors, 5, 4)
        for i, a in enumerate(authors):
            for r in range(4):
                seen = bags[i*4+r]["ordered_work_ids"]
                self.assertEqual(len(set(seen)), 5)
                self.assertEqual(set(seen), {x[0] for x in data[a]})
                for source in range(3):
                    np.testing.assert_array_equal(indices[i, source, r], indices[i, 0, r] + source)
        self.assertEqual(bags, d.collections(data, authors, 5, 4)[2])

    def test_valid_intersection_and_frequency_denominators(self):
        codes = np.array([[1, 0, 0], [2, -1, 1], [1, 1, 2]])
        bags = np.array([[0, 1, 2]])
        freq = d.frequencies(codes, bags)
        np.testing.assert_allclose(freq[0, :5], [0, 2/3, 1/3, 1/2, 1/2])
        # Structure distances are 1, 0.5 and 1. Style always differs.
        z = d.dispersion(codes, bags, 2)
        np.testing.assert_allclose(z[0], [5/6, np.std([1, .5, 1]), 1, 0])
        with self.assertRaises(ValueError):
            d.dispersion(codes, bags[:, :1], 2)

    def test_test_only_categories_and_missing_answers(self):
        x = np.array([[0., 1., 0.], [1., 0., 0.], [np.nan] * 3, [0., 0., 1.]])
        keep = np.array([True, True, False, False])
        z = d.transform(x, keep, np.array([.5, .5]), categorical=True)
        self.assertEqual(z.shape, (4, 2))
        np.testing.assert_allclose(z[2], 0)
        np.testing.assert_allclose(z[0], -z[1])

    def test_logistic_matches_analytic_solution(self):
        # The symmetric optimum satisfies lambda*b = 1/(1+exp(b)).
        beta = d.logistic(np.array([[-1.], [1.]]), np.array([0., 1.]), np.array([.5, .5]))
        self.assertAlmostEqual(beta[0], 0., places=6)
        self.assertAlmostEqual(d.RIDGE * beta[1], 1/(1+np.exp(beta[1])), places=6)

    def test_metrics_ties_cluster_weights_and_unequal_classes(self):
        authors = sorted(synthetic())
        w = d.cluster_weights(authors, 50)
        np.testing.assert_allclose(w.sum(axis=1), 1)
        np.testing.assert_allclose(w[:, :5].sum(axis=1), .5)
        scores = np.full((len(authors), 3, 2), .2)
        result = d.metrics(scores, "both", w)
        np.testing.assert_allclose(result["auroc"], .5)
        np.testing.assert_allclose(result["balanced_accuracy"], .5)
        scores[:, 1] = .8
        result = d.metrics(scores, "both", w)
        np.testing.assert_allclose(result["auroc"], .75)
        np.testing.assert_allclose(result["balanced_accuracy"], .75)
        np.testing.assert_allclose(result["human_fpr"], 0)

    def test_test_author_and_unseen_generator_do_not_train_model(self):
        groups = synthetic()
        _, folds = d.layout(groups)
        authors = sorted(folds)
        before, _ = d.predictions(groups, authors, folds, PANEL, [1, 2], 3)
        for _, triplet in groups[authors[0]]:
            triplet["human"] = {"s": ("changed",), "t": ("unseen",)}
        for a in authors:
            for _, triplet in groups[a]:
                triplet["cohere"] = {"s": ("unseen",)}
        after, _ = d.predictions(groups, authors, folds, PANEL, [1, 2], 3)
        for key in before:
            if key[0] == "groq":
                np.testing.assert_allclose(before[key][0, 1], after[key][0, 1], atol=1e-7)

    def test_end_to_end_detection_and_exports(self):
        groups = synthetic()
        coverage, folds = d.layout(groups)
        authors = sorted(folds)
        sizes = [1, 2, 5]
        lengths = {wid: dict(human=900, groq=100, cohere=100) for docs in groups.values() for wid, _ in docs}
        estimates, bags = d.predictions(groups, authors, folds, PANEL, sizes, 3, lengths=lengths)
        metrics, diffs = d.evaluate(estimates, authors, draws=60)
        self.assertEqual(len(metrics), 5 * (2 + 7 * 2))
        self.assertEqual(len(diffs), 5 * (1 + 11 * 2))
        for r in metrics:
            self.assertAlmostEqual(r["auroc"], 1.)
        for r in diffs:
            self.assertAlmostEqual(r["auroc"], 0.)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rq.export_predictions(out, estimates, bags, authors, folds)
            with (out/"predictions.csv").open(encoding="utf-8-sig") as f:
                self.assertEqual(len(list(csv.DictReader(f))), len(estimates)*10*3*3)
            self.assertEqual(json.loads((out/"collections.json").read_text()), bags)
            report.plot(out/"test.svg", metrics, sizes, 10)
            ET.parse(out/"test.svg")
            m = dict(counts={"matched": 50}, snapshot_utc="test", sizes=sizes, coverage=coverage,
                     detector_authors=10, detector_panel=PANEL, length_checks={"both_in_range":0,"by_model":[]}, repeats=3)
            report.render(out/"report.md", m, {"language_results": []}, metrics, diffs)
            self.assertIn("RQ3", (out/"report.md").read_text(encoding="utf8"))

    def test_held_work_remains_held_and_pending_blocks_fitting(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rq.pilot, "RUN", Path(tmp)), \
                patch.object(rq, "coordinator", return_value="stopped"):
            path = rq.pilot.checkpoint("a", "writer_hold")
            path.parent.mkdir(parents=True)
            rq.write_json(path, dict(provider="cohere", work_id="a"))
            self.assertEqual(rq.ready(["a"], False)["a"][0], "held")
            with self.assertRaises(SystemExit):
                rq.ready(["a", "b"], True)
            self.assertTrue(path.exists())

    def test_body_and_dimension_errors(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            rq.validate_score({"body_sha256": "wrong"}, "a", set(), {})
        with self.assertRaisesRegex(ValueError, "dimension"):
            rq.validate_score({"body_sha256": rq.pilot.rt.digest("a"), "dimensions": {}}, "a", {"x"}, {})


if __name__ == "__main__":
    unittest.main()
