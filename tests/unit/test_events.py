"""The event factory must produce what API Gateway really sends, or every handler test is misleading."""
import json

REQUIRED_KEYS = {"httpMethod", "resource", "path", "pathParameters", "queryStringParameters",
                 "headers", "body", "isBase64Encoded", "requestContext"}


def test_every_event_has_the_api_gateway_shape(events):
    for event in (events.get_product("p"), events.get_products(), events.create_product({"a": 1}),
                  events.update_product("p", {"a": 1}), events.delete_product("p")):
        assert REQUIRED_KEYS <= event.keys()
        assert event["isBase64Encoded"] is False
        assert event["requestContext"]["httpMethod"] == event["httpMethod"]
        assert event["requestContext"]["identity"]["userArn"] is None  # no IAM auth by default


def test_get_product(events):
    e = events.get_product("prod_123")
    assert (e["httpMethod"], e["resource"], e["path"]) == ("GET", "/products/{id}", "/products/prod_123")
    assert e["pathParameters"] == {"id": "prod_123"}
    assert e["body"] is None and e["queryStringParameters"] is None


def test_missing_id_gives_null_path_parameters_like_api_gateway(events):
    for e in (events.get_product(None), events.update_product(None, {}), events.delete_product(None)):
        assert e["pathParameters"] is None  # null, not {}


def test_get_products_with_and_without_category(events):
    assert events.get_products()["queryStringParameters"] is None
    assert events.get_products("Electronics")["queryStringParameters"] == {"category": "Electronics"}
    assert events.get_products()["pathParameters"] is None


def test_body_is_a_json_string_not_a_dict(events):
    e = events.create_product({"title": "Mouse"})
    assert isinstance(e["body"], str)
    assert json.loads(e["body"]) == {"title": "Mouse"}
    assert (e["httpMethod"], e["resource"], e["pathParameters"]) == ("POST", "/products", None)


def test_no_data_means_no_body(events):
    assert events.create_product()["body"] is None
    assert events.update_product("p")["body"] is None


def test_raw_body_overrides_data_so_tests_can_send_invalid_json(events):
    assert events.create_product(raw_body="{oops")["body"] == "{oops"
    assert events.update_product("p", raw_body="{oops")["body"] == "{oops"


def test_user_arn_lands_where_the_handlers_read_it(events):
    arn = "arn:aws:iam::123456789012:user/admin"
    assert events.create_product({}, user_arn=arn)["requestContext"]["identity"]["userArn"] == arn
    assert events.update_product("p", {}, user_arn=arn)["requestContext"]["identity"]["userArn"] == arn


def test_events_are_independent_copies(events):
    a, b = events.get_product("p"), events.get_product("p")
    a["headers"]["X-Test"] = "1"
    assert "X-Test" not in b["headers"]
