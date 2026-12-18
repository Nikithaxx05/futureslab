# Futures mechanics

Delivery metadata is provider-supplied. First notice is when physical delivery notices can begin, last trade is the final trading date, and expiry is the contractual termination date. Cash-settled contracts may omit first notice. Eligibility uses the earlier delivery-risk date and a configurable calendar-day buffer. Month codes sort by delivery year and month.

Curve spread is deferred minus front. Positive spreads indicate contango and negative spreads indicate backwardation for that pair. Annualized carry is 365 divided by maturity spacing in days, times log(front/deferred), defined for strictly positive prices and maturity spacing. This is a relative curve signal. Realized roll outcomes depend on contract price changes while positions are held.
