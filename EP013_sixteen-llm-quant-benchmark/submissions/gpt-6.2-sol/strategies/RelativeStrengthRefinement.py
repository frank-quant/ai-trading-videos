"""Two slow-momentum variants examined after the initial rotation search."""

from freqtrade.strategy import CategoricalParameter

from RelativeStrengthRotation import RelativeStrengthRotation


class RelativeStrengthRefinement(RelativeStrengthRotation):
    recipe = CategoricalParameter(
        ["slow_ensemble", "slow_low_risk"], default="slow_ensemble", space="buy",
    )
    regime = CategoricalParameter(["balanced", "tilt"], default="balanced", space="buy")

    def _recipes(self, log_close, returns, vol, eligible):
        medium, long, slow = (
            self._percentile(self._momentum(log_close, vol, days), eligible)
            for days in (42, 63, 84)
        )
        quiet = self._percentile(-vol, eligible)
        return {
            "slow_ensemble": (medium + long + slow) / 3,
            "slow_low_risk": 0.85 * slow + 0.15 * quiet,
        }
