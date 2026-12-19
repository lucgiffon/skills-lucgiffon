---
name: code-style
description: >
  Règles de code Python de Luc : principes, outillage, découpage des fonctions, typage, erreurs,
  logging, configuration, nommage, tests, base de données, taille de PR. Utiliser avant d'écrire,
  de modifier ou de relire du code Python (implémentation, revue de PR).
---

# Code Style

Personal coding practices to apply to any Python project, when writing code and when reviewing it. When a project already has its own conventions, follow the project first and use this file for everything it does not cover.

## Principles

- A program that crashes is better than a program that silently returns a wrong result.
- Simplicity first (YAGNI). Solve the problem that exists today. Do not add patterns, abstractions or configuration for a need that does not exist yet.
- DRY, but only for code that is really shared today. Do not move code into a shared library "in case". Exception: a lambda service always goes in a library.
- Any developer must be able to read the code. Clear names, short functions, linear flow.
- Pragmatism: deliver fast and correct rather than perfect and slow.
- A pull request stays under 300 lines of real Python code (added and modified, excluding tests and generated or lock files such as `uv.lock` and `requirements.txt`). Above that, split the ticket into sub-tickets, one pull request each. Exploratory sandbox or analysis work is exempt.
- The public interface (API contract, function signature, CLI arguments) matches the real need exactly. Not more, not less.

## Tooling

- Python 3.11+, one `pyproject.toml` per project, dependencies managed with `uv` (`uv sync --extra dev`, `uv run pytest`).
- `black` with line length 120, `isort` with the black profile.
- `pylint` (with `pylint_pydantic` when pydantic is used). Docstring checks, `too-many-arguments`, `line-too-long` and `fixme` are disabled.
- `mypy` in strict mode: `disallow_untyped_defs`, `disallow_incomplete_defs`, `check_untyped_defs`, `warn_return_any`. Tests are excluded from mypy.
- `vulture` for dead code, with a whitelist file for false positives.
- Fix a linter warning instead of suppressing it. When a suppression is unavoidable, use the explicit code (`# type: ignore[arg-type]`, `# pylint: disable=broad-exception-caught`) and keep it on the line that needs it.

## Function decomposition

Separate **orchestration functions** from **execution functions**.

- An execution function does one precise thing and decides nothing: fetch, parse, convert, compute, write.
- An orchestration function decides when to call what, and what to do with the result. Each line calls a well-named function for one step of the flow.
- Entry points (`main`, request handlers, CLI commands, job runners) are thin orchestrators: build the input, do the work, build the output, emit the side effects. No inline logic beyond this sequencing.
- Push parsing, computation and side effects (I/O, metrics, notifications) into separate top-level functions. A reader must be able to follow the flow from the entry point alone, without reading the body of each helper.
- Keep the flow linear: few branches, low indentation. Do not add an early return when it brings nothing.
- Prefer module-level functions. Use a class when there is real state to keep (a client with a session and credentials) or real polymorphism (several implementations of one interface).
- Prefix module-private helpers with `_`. Small closures inside a function are acceptable when they are used only there.
- A function can return a small tuple of related values. When the tuple grows or travels far, replace it with a dataclass.

```python
def build_inputs(event: dict[str, Any]) -> list[ClassificationInput]:
    validated_event = Event(**event)
    return [ClassificationInput(address=item.address, category=item.category) for item in validated_event.items]


def run_classification(inputs: list[ClassificationInput]) -> list[ClassificationResult]:
    api_token = get_api_token()
    return classify(inputs, api_token)


def build_metric_data(results: list[ClassificationResult], start_time: datetime) -> list[dict[str, Any]]:
    execution_time = (datetime.now() - start_time).total_seconds()
    num_unknown = len([r for r in results if r.answer == Answer.UNKNOWN])
    return create_metric_data(ENV, execution_time, len(results), num_unknown)


def handler(event: dict[str, Any]) -> dict[str, Any]:
    start_time = datetime.now()
    logger.info("Call received: %s", json.dumps(event))

    try:
        inputs = build_inputs(event)
        results = run_classification(inputs)

        metric_data = build_metric_data(results, start_time)
        emit_metrics(metric_data)

        return {"statusCode": 200, "body": serialize_results(results)}

    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.exception("Error in handler")
        return {"statusCode": 500, "body": json.dumps({"error": str(e)})}
```

### Classes and interfaces

When several implementations share one workflow, use an abstract base class with a public template method and abstract private steps. Create the instances with a factory function keyed by an enum.

```python
class BaseClient(ABC):
    def __init__(self) -> None:
        self.session = requests.Session()

    @abstractmethod
    def _prepare_payload(self, input_data: Request) -> dict:
        pass

    @abstractmethod
    def _send_request(self, payload: dict) -> requests.Response:
        pass

    @abstractmethod
    def _parse_response(self, response_data: dict) -> Estimate:
        pass

    def get_estimate(self, input_data: Request) -> Estimate:
        payload = self._prepare_payload(input_data)
        response = self._send_request(payload)
        response.raise_for_status()
        return self._parse_response(response.json())


def create_client(provider: ProviderEnum, secrets: dict) -> BaseClient:
    ...
```

Convert between internal enums and external values with an explicit mapping dict, not with a chain of `if`.

## Typing

- Annotate every function signature, including `-> None`.
- Do not abuse `cast`, `Any` or generics. Types must be easy to read. Use `cast` only where the type checker cannot know a fact that the code guarantees.
- Prefer typed structures over free dicts for intermediate and output data: pydantic models or dataclasses. Typed fields make data loss visible at parse time.
- Use `Literal` for small closed sets in signatures, and `Enum` for domain constants.

## Data models

- **pydantic** at the boundaries: validation of incoming requests, of external API responses, of files read from outside. Use `Field(..., description=...)` and constraints (`gt`, `lt`) instead of manual checks. Use `field_validator` for rules that constraints cannot express.
- **dataclasses** for internal results and value objects.
- Do not use pydantic for settings (no `pydantic-settings`).

## Enums

- Use `Enum` classes, never bare strings, for domain constants.
- Values are UPPERCASE and in English, the same as the member name (`SALE = "SALE"`). Decorate with `@unique`.
- When parsing from a string is needed, add a `from_str` method that normalizes the label and raises on an unknown value. Never return a default for an unknown label.
- Put enums used by several modules in one shared module.

```python
@unique
class MutationNature(Enum):
    SALE = "SALE"
    AUCTION = "AUCTION"

    @staticmethod
    def from_str(label: str) -> "MutationNature":
        if label.lower() in ("sale", "vente"):
            return MutationNature.SALE
        if label.lower() in ("auction", "adjudication"):
            return MutationNature.AUCTION

        raise NotImplementedError(f"Unknown mutation nature {label}")
```

## Error handling

- Handle each identified failure explicitly. Catch the specific exception type (`except ValueError`, `except requests.HTTPError`).
- In library code: catch the specific exception, log it, then re-raise. When the caller needs one failure type, wrap it in a domain exception with `raise DomainError(msg) from e`.
- In entry points: one broad catch around the flow, which logs with `logger.exception(...)` and then exits non-zero (`sys.exit(1)`) or returns an error response. This is the only accepted `broad-exception-caught`.
- Use `logger.exception(...)` in an `except` block that leads to a crash or an error return. Use `logger.error(...)` for handled failures without an exception object.
- Use `finally` to restore a state or release a resource (connections, disabled constraints). On a database error, roll back, then re-raise.
- An explicit fallback (try the next provider, use a local configuration) is acceptable. Log each failed attempt with a warning, count the attempts, and raise a clear error when all attempts fail.

Prohibited:

- `try/except: pass`.
- A silent `return None` (or empty value) on an unexpected exception.
- A broad `except Exception` without a log.
- Blind defensive code that hides a bug.

```python
def get_order(order_id: int) -> Order:
    response = requests.get(f"{BASE_URL}/orders/{order_id}", timeout=30)
    data = response.json()

    try:
        return Order(**data)
    except ValidationError as e:
        logger.error("API contract violated for order %s. Payload: %s. Errors: %s", order_id, data, e.errors())
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("job failed")
        sys.exit(1)
```

## Logging

- Use one shared project logger, never `print`. `print` is accepted only in a `__main__` block used for a local manual run.
- Use lazy `%` formatting in log calls, not f-strings: `logger.info("Processing %s", name)`.
- Levels:
  - `debug`: details useful during development (intermediate values, each item of a loop).
  - `info`: the main steps of the flow, the received input and the returned output, with the request id.
  - `warning`: a degraded but handled situation (fallback, skipped item, unknown value ignored).
  - `error` / `exception`: a failure.
- Send messages below WARNING to stdout and WARNING and above to stderr. Set the level from the environment (INFO in production, DEBUG locally) or from a debug flag in the request.
- Never log a secret. Sanitize error messages that can contain credentials (connection strings, SQL statements) before they propagate.

## Configuration and secrets

- Read the configuration from environment variables. Use `os.environ["X"]` when the value is required (a missing value must crash), and `os.environ.get("X", "default")` when it is optional.
- Local values come from a `.env` file that is never committed, with a committed `.env.sample` template. Document each new environment variable.
- Read the environment name once, in a module-level constant (`ENV = os.environ.get("ENVIRONMENT_NAME", "local")`). Skip external side effects (metrics publication, monitoring init) when `ENV == "local"`.
- Get secrets at runtime from a secret manager. Do not hardcode them.
- An operational switch (disable a provider, a feature) can be a comma-separated environment variable. Log unknown values in it with a warning.
- No settings framework.

## Naming and language

- Code, identifiers, comments, logs and docs are in English. Domain terms without a clear translation and dataset names can stay in their original language.
- Function names start with a verb that tells the role: `build_`, `create_`, `get_`, `parse_`, `compute_`, `run_`, `emit_`, `generate_`, `prepare_`, `validate_`, `apply_`.
- Booleans start with `is_`, `has_`, `skip_`. Counts use `num_` or the `_nb` suffix. Module constants are `UPPER_CASE`.
- Names are explicit, even when long (`link_parcels_communes_data`, `ordered_providers`). No unclear abbreviations.

## Comments and documentation

- No docstrings by default. Write one only when the code alone cannot convey the intent.
- Comments only explain the "why": a non-trivial decision, an effect at a distance, a workaround. Never the "what" or the "how" that the code already expresses.
- No dead code, unless a comment explains why it stays.
- Do not remove existing `todo` comments.
- README files are short: only the useful commands, each with what it does. A release checklist (bump version, review, local run, deploy to test, test, deploy to production, tag) can go at the end.
- Keep the project documentation up to date in the same change when a standard, a behavior or a data access changes. Each doc file starts with a frontmatter (`title`, `summary`, `read_when`) so an agent knows when to read it.

## Tests

- `pytest`. Group the tests of one function in a `class TestFunctionName`. Test names describe the scenario: `test_get_estimate_success_second_provider`.
- Target the critical business logic and the edge cases (empty input, limit values, invalid values), not 100 % coverage. Cover the passing **and** the failing paths.
- Use typed fixtures for sample inputs and mocks. Add `# pylint: disable=redefined-outer-name` at the top of test files that use fixtures.
- Mock external services (HTTP APIs, secret manager, cloud clients) with `unittest.mock.patch`, at the path where the module under test looks them up. Group several patches in one parenthesized `with (...)` block.
- Assert on the result and on the calls (`assert_called_once_with`, `call_count`, `call_args`).
- Each new feature has at least one real test. No placeholder test.
- In addition to unit tests, keep a local manual run script, or a `__main__` block with a sample input, that calls the real entry point end to end.

## Data and databases

- Always use parameterized SQL (`text(...)` with bound parameters). Never build SQL with string formatting from user input.
- For large loads, use bulk operations: copy into a temporary table, then `INSERT ... SELECT ... ON CONFLICT DO NOTHING`. Disable indexes and foreign keys during the load, and restore them in `finally`.
- Generate deterministic ids from business keys (hash then UUID) so loads are idempotent.
- Schema changes go through migrations, which the developer reads and tests locally.

## Observability

- Measure what matters: execution time, number of processed items, number of unknown or failed results, number of fallbacks.
- Build metric data in one function and emit it in another one. Log each metric locally, publish it only outside the local environment.
- Time slow steps with a timer decorator and print the statistics at the end of a batch job.

## Performance

- Reasonable: avoid obvious waste (useless loops, repeated I/O, row-by-row database writes) without over-optimizing.
- Use `asyncio` for concurrent I/O calls to external APIs.

## Dependencies and architecture

- Each new dependency is justified, not redundant with an existing one, and checked for vulnerabilities.
- Keep boilerplate files (deploy scripts, Dockerfile, infrastructure templates, runner scripts) identical across similar projects. Justify each difference.
- Be consistent with the existing code base: naming, structure and patterns already in place come first.
- Security: never commit `.env` files or secrets, no SQL injection, sanitize errors.
