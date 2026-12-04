"""Repeat predeclared τ² development tasks with scoped inspection enabled."""
import experiments.cross_tau2_pilot as pilot
from adapters.tau2.inspectable_reactive import InspectableTauAgent
pilot.TulgaReactiveTauAgent = InspectableTauAgent
if __name__ == '__main__': pilot.main()
