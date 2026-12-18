# Roll methodology

Calendar selection uses the nearest delivery month outside the delivery buffer. Liquidity rolls advance to the next eligible contract once its known volume or open interest exceeds the incumbent for the configured number of sessions. Ties reset the crossover count. Eligibility takes precedence over liquidity. Missing overlap makes continuous adjustment fail explicitly.

On a roll day, the raw series displays the new settlement. The backward additive series shifts prior prices by the roll-day new-minus-old settlement. The multiplicative series applies the new/old ratio when both prices are positive. Historical values affected by an incompatible ratio are null. Appending a future roll can change historical adjusted levels. Strategies use observed curves and within-contract price changes for signals.

Analytical roll records describe when selection changed. The transaction ledger records held positions changing at the next observed settlement, with signed order quantities and costs.
