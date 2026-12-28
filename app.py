#!/usr/bin/env python3
import aws_cdk as cdk

from aws_learning.aws_learning_stack import AwsLearningStack

app = cdk.App()

# One stack class, two independent environments: each gets its own API,
# Lambda functions and URL (.../dev/ and .../prod/). Nothing is shared.
for stage in ("dev", "prod"):
    AwsLearningStack(app, f"AwsLearningStack-{stage}", stage_name=stage)

app.synth()
