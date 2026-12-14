import json
from abc import ABC, abstractmethod
from enum import Enum
from dataclasses import dataclass

from docplex.mp.model import Model
from docplex.util.status import JobSolveStatus

from .model_data import ModelData


def hit_time_limit(status):
    return "time limit" in (status or "").lower() or "timelimit" in (status or "").lower()


class ProblemType(Enum):
    OPTIMIZATION_PROBLEM = 1
    FEASIBILITY_PROBLEM = 2

@dataclass
class DecisionVariables(ABC):
    pass

class OptimizationModel(ABC):
    def __init__(self, model_data, problem_type):
        # Shared optimization model state used by all formulations.
        self.problem_type = problem_type
        self.decision_vars = DecisionVariables()
        self.model = None
        self.res = None

        if not isinstance(model_data, ModelData):
            raise TypeError('model_data must be an instance of ModelData')

        self.data = model_data

    def setup_model(self, data):
        # Two-phase build: first declare variables, then add constraints.
        self.setup_variables()
        self.setup_constraints(data)

    @abstractmethod
    def setup_variables(self):
        pass

    @abstractmethod
    def setup_constraints(self, *data):
        pass

    @abstractmethod
    def solve(self, print_output):
        pass

    def additional_output_information(self):
        pass

    @abstractmethod
    def get_objective(self):
        pass

    @abstractmethod
    def write_solution(self, destination, filename):
        pass


class CplexModel(OptimizationModel, ABC):
    def __init__(self, model_name, model_data, problem_type=ProblemType.OPTIMIZATION_PROBLEM):
        super().__init__(model_data, problem_type)

        # Backing docplex model instance.
        self.model = Model(model_name)

    def solve(self, print_output, time_limit=1e+75):
        self.model.set_time_limit(time_limit)
        self.res = None
        self.res = self.model.solve(log_output=print_output)
        if print_output:
            self.model.print_information()
            print(self.model.solve_details)
            print(self.res)
            if self.res is not None:
                self.additional_output_information()

    def is_optimal(self):
        return (self.res is not None and
                self.res.solve_status == JobSolveStatus.OPTIMAL_SOLUTION)

    def get_objective(self):
        return self.res.objective_value if self.res is not None else None

    def get_status(self):
        return self.model.solve_details.status

    def get_solve_time(self):
        return self.model.solve_details.time

    def write_solution(self, destination, filename):
        # A saved Benders incumbent shares the evolving master model. Export
        # the saved solution object, not the most recent master assignment.
        with open(destination + filename + ".txt", "w", encoding="utf-8") as output:
            output.write(str(self.res))
        self.model.export_as_lp(destination + filename + ".lp")
        if self.res is not None:
            path = destination + filename + ".json"
            self.res.export(path)
            with open(path, encoding="utf-8") as infile:
                result = json.load(infile)
            with open(path, "w", encoding="utf-8") as outfile:
                json.dump(result, outfile, indent=4)
