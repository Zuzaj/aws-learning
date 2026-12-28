# Local testing with SAM CLI + DynamoDB Local. Needs Docker running, `brew install aws-sam-cli`,
# and your venv active (the same python that has the CDK packages). See README "Local testing".
FN    ?= GetProductFn
EVENT ?= events/get-product.json
LOCAL_TEMPLATE = cdk.out/AwsLearningStack-local.template.json

.PHONY: test local-db local-db-stop local-seed local-template local-invoke local-api events

test:                ## unit tests (no Docker, no AWS)
	python -m pytest tests -q

local-db:            ## start DynamoDB Local on :8000
	docker run --rm -d --name ddb-local -p 8000:8000 amazon/dynamodb-local

local-db-stop:
	docker stop ddb-local

local-seed:          ## (re)create the Products table with sample products
	python scripts/local_dynamodb.py --reset

local-template:      ## cdk synth + a copy of the template that points the Lambdas at DynamoDB Local
	cdk synth -q
	python scripts/make_local_template.py

local-invoke: local-template   ## make local-invoke FN=CreateProductFn EVENT=events/create-product.json
	sam local invoke $$(python scripts/make_local_template.py --resolve $(FN)) -t $(LOCAL_TEMPLATE) -e $(EVENT)

local-api: local-template      ## local API Gateway on http://localhost:3000
	sam local start-api -t $(LOCAL_TEMPLATE) --port 3000

events:              ## regenerate events/*.json from the test event factory
	python scripts/generate_events.py
