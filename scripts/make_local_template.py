#!/usr/bin/env python3
"""Turn the synthesized CDK template into one that `sam local` can run against DynamoDB Local.

`cdk synth` writes cdk.out/AwsLearningStack-dev.template.json. Locally, the Lambdas must talk to a
DynamoDB Local container instead of AWS, and SAM only passes environment variables that the
template declares, so we write a copy of the template with those variables filled in.
The CDK stack itself is untouched: nothing local-only is ever deployed.

    python scripts/make_local_template.py                 # writes cdk.out/AwsLearningStack-local.template.json
    python scripts/make_local_template.py --resolve GetProductFn   # prints the logical id SAM needs
"""
import argparse
import copy
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = ROOT / "cdk.out" / "AwsLearningStack-dev.template.json"
TARGET = ROOT / "cdk.out" / "AwsLearningStack-local.template.json"

# The Lambda container reaches DynamoDB Local running on the host through this name (Docker Desktop).
DEFAULT_ENDPOINT = "http://host.docker.internal:8000"


def build_local_template(template, *, endpoint=DEFAULT_ENDPOINT, table_name="Products"):
    """Return a copy of `template` whose Lambdas use DynamoDB Local. The input is not modified."""
    local = copy.deepcopy(template)

    # Bootstrap-version check is only meaningful when deploying to AWS.
    local.pop("Rules", None)
    local.get("Parameters", {}).pop("BootstrapVersion", None)

    overrides = {
        "STAGE_NAME": "local",
        "TABLE_NAME": table_name,
        "AWS_ENDPOINT_URL_DYNAMODB": endpoint,  # boto3 sends DynamoDB calls here instead of AWS
        "AWS_ACCESS_KEY_ID": "local",  # DynamoDB Local accepts any credentials,
        "AWS_SECRET_ACCESS_KEY": "local",  # but boto3 refuses to sign requests without some
    }
    for resource in local["Resources"].values():
        if resource["Type"] == "AWS::Lambda::Function":
            variables = resource["Properties"].setdefault("Environment", {}).setdefault("Variables", {})
            variables.update(overrides)
    return local


def find_function_id(template, name):
    """Logical id of the Lambda whose id starts with `name` (CDK appends a hash: GetProductFn4ECC714D)."""
    matches = [
        logical_id for logical_id, r in template["Resources"].items()
        if r["Type"] == "AWS::Lambda::Function" and logical_id.startswith(name)
    ]
    if len(matches) != 1:
        known = sorted(i for i, r in template["Resources"].items() if r["Type"] == "AWS::Lambda::Function")
        raise SystemExit(f"Expected exactly one function matching {name!r}, found {matches}. Known: {known}")
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--resolve", metavar="NAME", help="print the logical id of the function NAME and exit")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="DynamoDB Local URL as seen from the container")
    args = parser.parse_args()

    if not SOURCE.exists():
        raise SystemExit(f"{SOURCE.relative_to(ROOT)} not found. Run `cdk synth` first (or `make local-template`).")
    template = json.loads(SOURCE.read_text())

    if args.resolve:
        print(find_function_id(template, args.resolve))
        return 0

    TARGET.write_text(json.dumps(build_local_template(template, endpoint=args.endpoint), indent=2))
    print(TARGET.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
