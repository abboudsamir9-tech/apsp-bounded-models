import copy
import math
import os
import time
from abc import ABC, abstractmethod

from cplex.exceptions import CplexError
from docplex.mp.constants import ObjectiveSense
from docplex.mp.model import Model

from .optimization_model import CplexModel, hit_time_limit


class _DeadlineReached(Exception):
    """Only an expired decomposition budget triggers this exception."""


class MagnantiWongPapadakosBendersDecomposition(ABC):
    def __init__(self, name, master_problem, primal_sub_problem, dual_sub_problem, auxiliary_sub_problem, epsilon=1e-9):
        """
        Initialize Magnanti-Wong Benders Decomposition variables with the core point definition by Papadakos
        """
        self.name = name
        self.print_output = False

        # Global LB/UB bounds for Benders convergence checks.
        self.upper_bound = float('inf')
        self.lower_bound = float('-inf')
        self.epsilon = epsilon

        self.status = "not started"
        self.stage = None
        self.solver_status = None
        self.error = None

        self.master_problem_extract = None

        self.iteration = None
        self.iterations = 1000 # Default maximum number of iterations

        if not isinstance(master_problem, CplexModel):
            raise TypeError('Master problem must be an instance of CplexModel')
        if not isinstance(dual_sub_problem, CplexModel):
            raise TypeError('Sub-problem must be an instance of CplexModel')
        if not isinstance(primal_sub_problem, CplexModel) :
            raise TypeError('Sub-problem must be an instance of CplexModel')
        if not isinstance(auxiliary_sub_problem, CplexModel) :
            raise TypeError('Sub-problem must be an instance of CplexModel')


        self.master_problem = master_problem
        self.dual_sub_problem = dual_sub_problem
        self.best_master_problem = None
        self.best_master_problem_extract = None
        self.best_dual_sub_problem = None
        self.best_auxiliary_sub_problem = None

        self.primal_sub_problem = primal_sub_problem
        self.auxiliary_sub_problem = auxiliary_sub_problem

        # Create fresh model instances for master/primal templates.
        self.master_problem.model = Model(self.master_problem.model.name)
        self.primal_sub_problem.model = Model(self.primal_sub_problem.model.name)

        self.master_problem.setup_variables()
        self.primal_sub_problem.setup_variables()

        self.master_problem.setup_constraints(0)

        self.core_point = None
        self.previous_core_point = None

        self.solve_time = None
        self.iteration_count = 0

        self.log_verbosity = 2



    def set_iterations(self, iterations):
        """
        Specify max number of iterations before solving terminates
        """
        self.iterations = iterations

    def solve(self, print_output, log_verbosity=0, time_out=None,
              log_destination="", log_file_name="log"):
        self.log_verbosity = log_verbosity if print_output else 0
        self.print_output = print_output
        start = time.monotonic()
        self._deadline = None if time_out is None else start + time_out
        self.status = "running"
        self.stage = self.error = self.solver_status = self.iteration = None
        self.iteration_count = 0
        try:
            self.__solve()
        except _DeadlineReached:
            self.status = "time limit exceeded"
        except Exception as exc:
            self.status = "solver error" if isinstance(exc, CplexError) else "error"
            self.error = f"{type(exc).__name__}: {exc}"
            try:
                self.write_error_log(log_destination, log_file_name)
            except Exception as log_exc:
                self.error += f" (diagnostic export failed: {log_exc})"
            print(self.error)
        finally:
            self.solve_time = time.monotonic() - start

    def _remaining(self):
        if self._deadline is None:
            return None
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise _DeadlineReached
        return remaining

    def _solve_stage(self, problem):
        remaining = self._remaining()
        kwargs = {} if remaining is None else {"time_limit": remaining}
        problem.solve(print_output=self.log_verbosity == 2, **kwargs)
        self.solver_status = problem.get_status()
        if hit_time_limit(self.solver_status):
            self.status = "time limit exceeded"
            return False
        if not problem.is_optimal():
            self.status = f"{self.stage} {self.solver_status or 'no solution'}"
            return False
        if not math.isfinite(problem.get_objective()):
            raise ValueError(f"Invalid objective from {self.stage}")
        return True

    def __solve(self):
        for iteration in range(self.iterations):
            self.stage = "master problem"
            self.solver_status = None
            self._remaining()
            self.iteration = iteration  # Legacy CLI field is a zero-based index.
            self.iteration_count = iteration + 1  # Includes an interrupted attempt.
            if iteration:
                self.__apply_cuts()
            if not self._solve_stage(self.master_problem):
                return
            self.__extract_master_problem_results()

            self.stage = "dual sub problem"
            self.solver_status = None
            dual = self.dual_sub_problem
            dual.model = Model(dual.model.name)
            dual.setup_variables()
            dual.setup_constraints(self.master_problem_extract)
            if not self._solve_stage(dual):
                return
            self.__calculate_core_point(iteration)

            self.stage = "aux sub problem"
            self.solver_status = None
            aux = self.auxiliary_sub_problem
            aux.model = Model(aux.model.name)
            aux.setup_variables()
            aux.setup_constraints(self.master_problem_extract, self.core_point,
                                  dual.get_objective())
            if not self._solve_stage(aux):
                return

            master_value = self.master_problem.get_objective()
            trial_value = dual.get_objective()
            if self.master_problem.model.objective_sense == ObjectiveSense.Maximize:
                self.upper_bound = master_value
                self.lower_bound = max(self.lower_bound, trial_value)
                best = trial_value == self.lower_bound
            else:
                self.lower_bound = master_value
                self.upper_bound = min(self.upper_bound, trial_value)
                best = trial_value == self.upper_bound
            if best:
                self.best_dual_sub_problem = copy.copy(dual)
                self.best_auxiliary_sub_problem = copy.copy(aux)
                self.best_master_problem = copy.copy(self.master_problem)
                self.best_master_problem_extract = copy.copy(self.master_problem_extract)

            self.stage = "convergence"
            self._remaining()
            if self.log_verbosity:
                print(f"Iteration {iteration}: LB={self.lower_bound}, UB={self.upper_bound}")
            if self.upper_bound - self.lower_bound < self.epsilon:
                self.status = "optimal solution"
                return

        # The loop falls through only after every allowed attempt failed to converge.
        self.status = "iteration limit exceeded"

    @abstractmethod
    def __extract_master_problem_results(self):
        """
         Extracts the relevant trail values from the mater problem solution results
        """
        pass

    @abstractmethod
    def __apply_cuts(self):
        """
        Applies logic based benders cuts
        """
        pass

    @abstractmethod
    def __calculate_core_point(self, iteration):
        pass

    def get_status(self):
        return self.status

    def get_objective(self):
        """
        Returns the best incumbent objective, or None before any complete trial.
        """
        if self.best_master_problem_extract is None:
            return None
        if self.master_problem.model.objective_sense == ObjectiveSense.Maximize:
            return self.lower_bound
        elif self.master_problem.model.objective_sense == ObjectiveSense.Minimize:
            return self.upper_bound

    def get_solve_time(self):
        """
        Returns the solve time
        """
        return self.solve_time

    def get_iteration_count(self):
        """
        Returns the number of started iterations, including an interrupted one.
        """
        return self.iteration_count

    def write_solution(self, destination, filename):
        """Export the best completed trial, never a failed or partial iteration."""
        if self.best_master_problem_extract is None:
            raise ValueError("No Benders incumbent to export")
        self.primal_sub_problem.setup_constraints(self.best_master_problem_extract)
        self.primal_sub_problem.solve(False)
        if not self.primal_sub_problem.is_optimal():
            raise ValueError(f"Primal reconstruction failed: {self.primal_sub_problem.get_status()}")
        self.best_master_problem.write_solution(destination, filename + '_master')
        self.best_dual_sub_problem.write_solution(destination, filename + '_sub')
        self.best_auxiliary_sub_problem.write_solution(destination, filename + '_aux')
        self.primal_sub_problem.write_solution(destination, filename + '_primal_sub')

    def write_error_log(self, destination, filename):
        """Export available diagnostics without launching a second solve."""
        directory = os.path.join(destination, "error_log", "")
        os.makedirs(directory, exist_ok=True)
        for label, problem in (("master", self.master_problem),
                               ("sub", self.dual_sub_problem),
                               ("aux", self.auxiliary_sub_problem)):
            problem.write_solution(directory, f"{filename}_{label}_ERRORLOG")
