import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src import pipeline_tasks as tasks
from src.registry import evaluate_promotion


POLICY = {
    "policy_version": "1.0",
    "source_group": 8,
    "data_quality": {
        "minimum_valid_ratio": 0.80,
        "minimum_recent_records": 100
    },
    "initial_training": {
        "minimum_accumulated_records": 1000
    },
    "retraining": {
        "minimum_data_growth_ratio": 0.20,
        "psi_threshold": 0.25,
        "new_category_ratio_threshold": 0.05,
        "mae_degradation_threshold": 0.10
    },
    "promotion": {
        "minimum_mae_improvement": 0.03,
        "maximum_rmse_degradation": 0.01
    }
}




class TrainingBranchTests(unittest.TestCase):

    def evaluate_branch(self, duplicate=False, drift=False):

        results = {
            "store_raw_batch": {
                "batch_id": "controlled-test-batch"
            },
            "preprocess_data": {
                "valid_ratio": 1.0,
                "clean_records_for_batch": 1000,
                "duplicate_batch": duplicate
            },
            "detect_new_categories": {
                "reference": {
                    "version": "4",
                    "accumulated_clean_records_at_training": 100000
                },
                "report": {
                    "new_category_ratio": 0.0
                }
            },
            "detect_data_drift": {
                "drift": {
                    "drift_detected": drift,
                    "significant_drift_columns": (
                        ["price"] if drift else []
                    )
                },
                "performance": {
                    "mae_degradation": 0.02
                }
            }
        }

        with (
            patch.object(tasks, "policy", return_value=POLICY),
            patch.object(
                tasks, "pull",
                side_effect=lambda context, task_id: results[task_id]
            ),
            patch.object(
                tasks, "accumulated_count",
                return_value=101000
            ),
            patch.object(tasks, "save_validation") as validation,
            patch.object(tasks, "update_run") as update
        ):
            branch = tasks.decide_training_task(
                run_id="controlled-training-test"
            )

        return (
            branch,
            validation.call_args.args[-1],
            update.call_args.kwargs
        )

    def test_no_trigger_selects_skip(self):
        branch, result, audit = self.evaluate_branch()

        self.assertEqual(branch, "skip_training")
        self.assertEqual(result["decision"], "SKIP_TRAINING")
        self.assertEqual(
            result["reasons"][0]["code"],
            "NO_RETRAINING_TRIGGER"
        )
        self.assertEqual(audit["production_version"], "4")

    def test_duplicate_batch_selects_skip(self):
        branch, result, audit = self.evaluate_branch(
            duplicate=True
        )

        self.assertEqual(branch, "skip_training")
        self.assertEqual(result["decision"], "SKIP_TRAINING")
        self.assertEqual(
            result["reasons"][0]["code"],
            "DUPLICATE_BATCH"
        )

    def test_drift_selects_training(self):
        branch, result, audit = self.evaluate_branch(
            drift=True
        )

        self.assertEqual(branch, "train_candidate_model")
        self.assertEqual(result["decision"], "TRAIN")
        self.assertTrue(
            any(
                reason["code"] == "DATA_DRIFT"
                for reason in result["reasons"]
            )
        )

    def test_skip_finishes_history(self):

        with patch.object(tasks, "finish_run") as finish:

            tasks.skip_training_task(
                run_id="controlled-skip-test"
            )

            finish.assert_called_once_with(
                "controlled-skip-test",
                "SKIPPED_TRAINING"
            )

    def test_training_without_authorization_is_blocked(self):

        with patch.object(
            tasks,
            "get_training_decision",
            return_value={"decision": "SKIP_TRAINING"}
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Training not authorized"
            ):
                tasks.train_candidate_task()


class PromotionBranchTests(unittest.TestCase):

    REFERENCE = {
        "mae": 50000,
        "rmse": 60000
    }

    def select_branch(self, candidate):

        comparison = evaluate_promotion(
            candidate,
            self.REFERENCE,
            POLICY
        )

        with patch.object(
            tasks,
            "pull",
            return_value=comparison
        ):
            branch = tasks.decide_promotion_task()

        return branch, comparison

    def test_insufficient_mae_selects_rejection(self):

        branch, result = self.select_branch({
            "mae": 49500,
            "rmse": 59500
        })

        self.assertEqual(branch, "reject_model")
        self.assertFalse(result["mae_pass"])
        self.assertTrue(result["rmse_pass"])

    def test_rmse_degradation_selects_rejection(self):

        branch, result = self.select_branch({
            "mae": 47500,
            "rmse": 61200
        })

        self.assertEqual(branch, "reject_model")
        self.assertTrue(result["mae_pass"])
        self.assertFalse(result["rmse_pass"])

    def test_approved_candidate_selects_promotion(self):

        branch, result = self.select_branch({
            "mae": 45000,
            "rmse": 57000
        })

        self.assertEqual(branch, "promote_model")
        self.assertTrue(result["approved"])


class RejectionSafetyTests(unittest.TestCase):

    def execute_rejection(
        self,
        approved=False,
        current_version="4",
        candidate_version="5",
        reference_version="4"
    ):

        client = MagicMock()
        connection = MagicMock()

        results = {
            "register_candidate_in_mlflow": {
                "model_version": candidate_version
            },
            "compare_with_production": {
                "approved": approved,
                "production_version": reference_version
            }
        }

        with (
            patch.object(
                tasks, "pull",
                side_effect=lambda context, task_id: results[task_id]
            ),
            patch.object(
                tasks, "get_client",
                return_value=client
            ),
            patch.object(
                tasks, "get_connection",
                return_value=connection
            ),
            patch.object(
                tasks, "get_production_version",
                return_value=SimpleNamespace(
                    version=current_version
                )
            ),
            patch.object(tasks, "update_run") as update,
            patch.object(tasks, "finish_run") as finish
        ):
            try:
                result = tasks.reject_model_task(
                    run_id="controlled-reject-test"
                )
            finally:
                client.set_registered_model_alias.assert_not_called()
                client.delete_registered_model_alias.assert_not_called()

        return result, client, connection, update, finish

    def test_rejected_candidate_preserves_champion(self):

        result, client, connection, update, finish = (
            self.execute_rejection()
        )

        self.assertEqual(result, {
            "decision": "REJECT",
            "candidate_version": "5",
            "production_version": "4"
        })

        client.set_model_version_tag.assert_called_once_with(
            tasks.MODEL_NAME,
            "5",
            "promotion_decision",
            "REJECT"
        )

        self.assertEqual(
            update.call_args.kwargs["promotion_decision"],
            "REJECT"
        )

        self.assertEqual(
            update.call_args.kwargs["production_version"],
            "4"
        )

        finish.assert_called_once_with(
            "controlled-reject-test",
            "REJECTED"
        )

        cursor = (
            connection.__enter__.return_value
            .cursor.return_value.__enter__.return_value
        )

        cursor.execute.assert_called_once_with(
            "SELECT pg_advisory_xact_lock(83009)"
        )

    def test_approved_candidate_cannot_be_rejected(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Approved candidate cannot be rejected"
        ):
            self.execute_rejection(approved=True)

    def test_changed_production_blocks_rejection(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Production changed during comparison"
        ):
            self.execute_rejection(current_version="6")

    def test_active_candidate_cannot_be_rejected(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Candidate already active"
        ):
            self.execute_rejection(candidate_version="4")

    def test_unapproved_candidate_cannot_be_promoted(self):

        results = {
            "register_candidate_in_mlflow": {
                "model_version": "5"
            },
            "compare_with_production": {
                "approved": False,
                "production_version": "4"
            }
        }

        with (
            patch.object(
                tasks, "pull",
                side_effect=lambda context, task_id: results[task_id]
            ),
            patch.object(tasks, "get_client") as client,
            patch.object(tasks, "get_connection") as connection
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "Promotion not authorized"
            ):
                tasks.promote_model_task()

            client.assert_not_called()
            connection.assert_not_called()


class FinalizationTests(unittest.TestCase):

    def test_valid_terminal_states(self):

        for status in (
            "SKIPPED_TRAINING",
            "REJECTED",
            "PROMOTED"
        ):

            with self.subTest(status=status):

                history = {
                    "batch_id": "controlled-test-batch",
                    "training_decision": (
                        "SKIP_TRAINING"
                        if status == "SKIPPED_TRAINING"
                        else "TRAIN"
                    ),
                    "candidate_version": None,
                    "production_version": "4",
                    "promotion_decision": None,
                    "final_status": status
                }

                with patch.object(
                    tasks, "get_run_history",
                    return_value=history
                ):
                    result = tasks.notify_result_task(
                        run_id="controlled-finalization-test"
                    )

                self.assertEqual(
                    result["final_status"],
                    status
                )

    def test_invalid_terminal_state_is_blocked(self):

        with patch.object(
            tasks,
            "get_run_history",
            return_value={"final_status": "RUNNING"}
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Unexpected terminal status"
            ):
                tasks.notify_result_task(
                    run_id="controlled-finalization-test"
                )


if __name__ == "__main__":
    unittest.main()
