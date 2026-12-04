"""Separate forced-bounded τ² development run; baseline remains unchanged."""
import experiments.cross_tau2_pilot as pilot
from adapters.tau2.forced_views import ForcedViewTauAgent
pilot.TulgaReactiveTauAgent=ForcedViewTauAgent
if __name__=='__main__':pilot.main()
