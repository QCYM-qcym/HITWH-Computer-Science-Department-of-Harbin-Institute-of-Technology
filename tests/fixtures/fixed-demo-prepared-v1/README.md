# Registered artificial prepared input

SYNTHETIC_ONLY. These five members preserve the already registered preparation
of the hand-authored three-day demo. They contain no source dataset or learned
model. The raw input and invented IF/AE scores remain in the existing builders.

The prepared manifest SHA-256 is
`e44d38f669cbff3622c2599baa920bf6aa083310dfa25217d404cee461b714ea`.
The ordered raw/prepared/IF/current-AE/H30-AE identity digest remains
`9265061c97d9d2b66a59544cdd4935b6c36d5c55fe1d1d58268ad54510093bab`.

The fixed demo loads these bytes through the existing strict codec and checks
their derivation against the artificial raw package. Re-running floating-point
preparation with a different NumPy CPU dispatch can change low bits and package
identities. Do not regenerate these members or change the registered digests to
accommodate a new runtime. Preparation itself remains covered by the core tests;
the deliberately invalid-history case still uses that live preparation path.
