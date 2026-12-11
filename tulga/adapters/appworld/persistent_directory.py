"""Snapshot only authorized discovered names, rebuilding current contracts on restore."""

from tulga.adapters.appworld.semantic_directory import SemanticDirectory


class PersistentSemanticDirectory(SemanticDirectory):
    def snapshot_state(self):
        return {"version": 1, "discovered_actions": sorted(self.discovered)}

    def restore_state(self, state):
        names = (
            state.get("discovered_actions")
            if isinstance(state, dict) and state.get("version") == 1
            else None
        )
        if (
            not isinstance(names, list)
            or any(not isinstance(n, str) or n not in self.source.docs for n in names)
            or len(set(names)) != len(names)
        ):
            raise ValueError("invalid or unauthorized discovered-action snapshot")
        self.discovered = {n: self.source.docs[n] for n in names}
