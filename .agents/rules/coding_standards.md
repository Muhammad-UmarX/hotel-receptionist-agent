# Coding Standards & Lessons Learned

## Repository & Data Layer Standards
1. **Repository Method Contracts:**
   - Always verify concrete method names in [BaseRepository](file:///x:/LangGraph/Projects/hotel_receptionist/app/db/repositories/base.py) before writing service or domain calls.
   - Standard CRUD methods on repositories:
     - `add(entity)`: Adds entity to session and flushes (also aliased to `create(entity)`).
     - `delete(entity)`: Deletes entity from session and flushes.
     - `refresh(entity)`: Reloads entity attributes.
     - `get_by_id(id)`: Fetches record by primary key.
     - `get_all(offset, limit)`: Paginated list.
     - `count()`: Total record count.
     - `exists(id)`: Checks presence of primary key.
   - Do not assume ad-hoc method names without verifying the repository's public interface.

2. **Accurate Unit Test Mocking (Avoid Unconstrained Mocks):**
   - Unconstrained `MagicMock()` silently accepts non-existent method calls (such as `mock_repo.invalid_method()`), allowing broken code to pass unit tests while failing in integration/production.
   - Use `create_autospec(ConcreteClass)` or `MagicMock(spec=ConcreteClass)` whenever mocking repositories or dependencies to ensure mocks strictly adhere to the real class interface.

3. **Verification Before Refactoring:**
   - Always run unit tests against the real virtual environment (`uv run --extra dev pytest ...`) to validate both mock and integration behavior.
