"""Exercise the real decomposition loop and CLI without importing IBM binaries."""
import importlib
import json
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

import solve_instance


@pytest.fixture
def driver(monkeypatch):
    # Use a private package name so an installed solver and other tests remain untouched.
    package = ModuleType("_engine_test")
    package.__path__ = [str(solve_instance.ROOT / "combinatorial_optimization_tools")]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    for name in ("cplex.exceptions", "docplex.mp.model", "docplex.mp.constants", "docplex.util.status"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    sys.modules["cplex.exceptions"].CplexError = type("FakeCplexError", (Exception,), {})
    sys.modules["docplex.mp.model"].Model = lambda name: SimpleNamespace(name=name, objective_sense="min")
    sys.modules["docplex.mp.constants"].ObjectiveSense = SimpleNamespace(Minimize="min", Maximize="max")
    sys.modules["docplex.util.status"].JobSolveStatus = SimpleNamespace(OPTIMAL_SOLUTION="ok")
    name = "_engine_test.magnanti_wong_papadakos_benders_decomposition"
    engine = importlib.import_module(name)

    class Example(engine.MagnantiWongPapadakosBendersDecomposition):
        def _MagnantiWongPapadakosBendersDecomposition__extract_master_problem_results(self):
            self.master_problem_extract = {"iteration": self.iteration}

        def _MagnantiWongPapadakosBendersDecomposition__apply_cuts(self):
            pass

        def _MagnantiWongPapadakosBendersDecomposition__calculate_core_point(self, iteration):
            pass

    def problem():
        item = Mock(spec=engine.CplexModel)
        item.model = engine.Model("test")
        item.is_optimal.return_value = True
        item.get_status.return_value = "optimal"
        item.get_objective.return_value = 5
        return item

    obj = Example("test", problem(), problem(), problem(), problem())
    obj.write_error_log = Mock()
    obj.set_iterations(1)
    try:
        yield obj
    finally:
        for key in list(sys.modules):
            if key.startswith("_engine_test."):
                sys.modules.pop(key)


@pytest.mark.parametrize("limit", [1, 3])
@pytest.mark.parametrize("converges", [False, True])
def test_last_iteration(driver, limit, converges):
    driver.set_iterations(limit)
    driver.master_problem.get_objective.side_effect = lambda: (
        5 if converges and driver.iteration == limit - 1 else 4)
    driver.solve(True, log_verbosity=1)
    assert driver.get_status() == ("optimal solution" if converges else "iteration limit exceeded")
    assert driver.iteration == limit - 1
    assert driver.get_iteration_count() == limit
    assert driver.get_objective() == 5


def test_deadline_before_first_attempt(driver):
    driver.solve(False, time_out=0)
    assert driver.get_status() == "time limit exceeded"
    assert driver.iteration is None and driver.get_iteration_count() == 0
    assert driver.get_objective() is None
    driver.master_problem.solve.assert_not_called()


@pytest.mark.parametrize("field,raw,expected", [
    ("master_problem", "integer infeasible", "master problem integer infeasible"),
    ("dual_sub_problem", "unbounded", "dual sub problem unbounded"),
    ("auxiliary_sub_problem", "infeasible", "aux sub problem infeasible"),
    ("master_problem", "time limit exceeded, feasible", "time limit exceeded"),
])
def test_unsolved_stage(driver, field, raw, expected):
    problem = getattr(driver, field)
    problem.get_status.return_value = raw
    problem.is_optimal.return_value = False
    driver.solve(False)
    assert driver.get_status() == expected
    assert driver.solver_status == raw
    assert driver.get_objective() is None
    problem.get_objective.assert_not_called()


def test_runtime_error_and_logging_failure(driver):
    driver.master_problem.solve.side_effect = RuntimeError("model failed")
    driver.write_error_log.side_effect = OSError("no space")
    driver.solve(False)
    assert driver.get_status() == "error"
    assert "model failed" in driver.error and "no space" in driver.error


def test_solver_error(driver):
    driver.master_problem.solve.side_effect = sys.modules["cplex.exceptions"].CplexError("failed")
    driver.solve(False)
    assert driver.get_status() == "solver error"


@pytest.mark.parametrize("key", ["BB", "BQB"])
@pytest.mark.parametrize("interrupted", [True, False])
def test_cli_sidecar(driver, monkeypatch, tmp_path, key, interrupted):
    if interrupted:
        driver.set_iterations(2)
        driver.master_problem.get_objective.return_value = 4
        driver.master_problem.get_status.side_effect = ["optimal", "time limit exceeded"]
    monkeypatch.setattr(solve_instance, "build_model", lambda *args: driver)
    driver.write_solution = Mock()
    verifier = Mock(return_value="verification successful | matching objectives")
    monkeypatch.setitem(sys.modules, "verify_instance", SimpleNamespace(verify_solution=verifier))
    output = tmp_path / "result.json"
    rc = solve_instance.main(["--model", key, "--json-out", str(output),
                              "--output-dir", str(tmp_path), "--iteration-limit", "2"])
    row, = json.loads(output.read_text(encoding="utf-8"))
    assert rc == int(interrupted)
    assert row["has_incumbent"] and row["optimal"] == (not interrupted)
    assert row["mu"] == (5 if key == "BB" else 0.2)
    assert row["iterations"] == int(interrupted)
    assert row["iteration_count"] == 1 + int(interrupted)
    assert verifier.called == driver.write_solution.called == (not interrupted)
    if not interrupted:
        assert verifier.call_args.kwargs["reference_objective"] == row["mu"]


def test_mismatching_reconstructed_period(driver, monkeypatch, tmp_path):
    monkeypatch.setattr(solve_instance, "build_model", lambda *args: driver)
    driver.write_solution = Mock()
    verifier = Mock(return_value="verification successful | !mismatching objectives!")
    monkeypatch.setitem(sys.modules, "verify_instance", SimpleNamespace(verify_solution=verifier))
    assert solve_instance.main(["--model", "BB", "--output-dir", str(tmp_path)]) == 1
