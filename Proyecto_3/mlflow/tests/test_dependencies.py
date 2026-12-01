import sys
import unittest

from importlib.metadata import version

import mlflow
import boto3
import psycopg2
import sqlalchemy


class DependencyTests(unittest.TestCase):

    def test_python_version(self):
        self.assertEqual(sys.version_info[:2], (3, 11))

    def test_mlflow_version(self):
        self.assertEqual(version("mlflow"), "3.5.1")

    def test_postgres_driver(self):
        self.assertEqual(
            version("psycopg2-binary"), "2.9.13"
        )

    def test_boto3_version(self):
        self.assertEqual(
            version("boto3"), "1.43.123"
        )

    def test_botocore_version(self):
        self.assertEqual(
            version("botocore"), "1.43.123"
        )

    def test_sqlalchemy_version(self):
        self.assertEqual(
            version("sqlalchemy"), "2.0.55"
        )

    def test_mlflow_client(self):
        self.assertTrue(
            callable(mlflow.MlflowClient)
        )

    def test_postgres_connection_interface(self):
        self.assertTrue(
            callable(psycopg2.connect)
        )


if __name__ == "__main__":
    unittest.main()
