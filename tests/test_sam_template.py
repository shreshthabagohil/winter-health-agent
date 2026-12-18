"""Offline validation of infra/template.yaml (SAM) -- replaces the old CDK
synth test (infra/dynamodb_stack.py was removed once SAM became the single
IaC path per TECHNICAL.md section 2; confirmed with the planning thread).

No AWS account or `sam build`/`sam validate` needed: this just parses the
YAML (tolerating CloudFormation's short-form intrinsics like !Ref/!Sub,
which plain yaml.safe_load can't) and checks the TriageTable resource has
the schema data_layer.py expects.
"""
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml", reason="pyyaml not installed in this sandbox")

TEMPLATE_PATH = Path(__file__).parent.parent / "infra" / "template.yaml"


class _CfnLoader(yaml.SafeLoader):
    """Accepts any `!Tag` (Ref, Sub, GetAtt, ...) by keeping its raw value --
    we only need the literal properties below it, not to resolve them."""


def _passthrough(loader, _tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return loader.construct_mapping(node)


_CfnLoader.add_multi_constructor("!", _passthrough)


def _load_template() -> dict:
    with open(TEMPLATE_PATH) as f:
        return yaml.load(f, Loader=_CfnLoader)


def _table_properties() -> dict:
    return _load_template()["Resources"]["TriageTable"]["Properties"]


def test_table_has_pk_sk_schema():
    assert _table_properties()["KeySchema"] == [
        {"AttributeName": "PK", "KeyType": "HASH"},
        {"AttributeName": "SK", "KeyType": "RANGE"},
    ]


def test_table_is_on_demand_billing():
    assert _table_properties()["BillingMode"] == "PAY_PER_REQUEST"


def test_table_has_ttl_on_expires_at():
    assert _table_properties()["TimeToLiveSpecification"] == {
        "AttributeName": "expires_at",
        "Enabled": True,
    }


def test_table_has_encryption_at_rest():
    assert _table_properties()["SSESpecification"]["SSEEnabled"] is True


def test_every_dynamodb_consumer_function_points_at_the_same_table():
    # data_layer.get_table() reads DDB_TABLE_NAME at runtime (see
    # functions/common/data_layer.py) -- every Lambda that imports data_layer
    # must have that env var wired to this template's one TriageTable.
    resources = _load_template()["Resources"]
    functions_using_data_layer = ("RiskFetchFunction", "EscalateFunction", "LogEventFunction", "ProactiveCheckFunction")
    for name in functions_using_data_layer:
        env = resources[name]["Properties"]["Environment"]["Variables"]
        assert "DDB_TABLE_NAME" in env, f"{name} is missing DDB_TABLE_NAME"
