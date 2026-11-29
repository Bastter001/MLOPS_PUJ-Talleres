import runpy
import unittest

from pathlib import Path


class DAGTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        path = Path(
            "/opt/airflow/dags/real_estate_mlops.py"
        )

        cls.dag = runpy.run_path(
            str(path)
        )["dag"]

    def test_task_count(self):

        self.assertEqual(
            len(self.dag.tasks),
            19
        )

    def test_training_branch(self):

        task = self.dag.get_task(
            "decide_training"
        )

        self.assertEqual(
            task.downstream_task_ids,
            {
                "train_candidate_model",
                "skip_training"
            }
        )

    def test_promotion_branch(self):

        task = self.dag.get_task(
            "decide_promotion"
        )

        self.assertEqual(
            task.downstream_task_ids,
            {
                "promote_model",
                "reject_model"
            }
        )

    def test_terminal_join(self):

        task = self.dag.get_task(
            "notify_or_log_result"
        )

        self.assertEqual(
            task.upstream_task_ids,
            {
                "skip_training",
                "promote_model",
                "reject_model"
            }
        )

        self.assertEqual(
            task.trigger_rule,
            "none_failed_min_one_success"
        )

    def test_ingestion_retries(self):

        task = self.dag.get_task(
            "fetch_batch_from_api"
        )

        self.assertEqual(
            task.retries,
            0
        )

    def test_max_active_runs(self):

        self.assertEqual(
            self.dag.max_active_runs,
            1
        )


if __name__ == "__main__":
    unittest.main()
