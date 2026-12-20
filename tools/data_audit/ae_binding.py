"""Bind a saved AE projection to an already verified release input pair.

Callers first verify raw/prepared derivation and construct the pair from those
same packages. This step cannot re-establish raw content, execution or origin.
"""
from __future__ import annotations

from traffic_anomaly import release_ae_result_contract as contract
from traffic_anomaly import release_autoencoder as ae
from traffic_anomaly import release_if_result_contract as if_contract
from traffic_anomaly.release_model_inputs import ReleaseModelInputPair


def verify_ae_binding(package: contract.ReleaseAEResultPackage, pair: ReleaseModelInputPair) -> None:
    """Check the package, selected view's finite float32 inputs and exact alignment."""
    try:
        # The AE codec checks its own configuration, Q99, strict predictions,
        # channel scores and identities. It does not bind an external pair.
        contract.encode_release_ae_result_package(package)
        numeric = ae._admit(pair, package.context.view)
        # This shared comparison reads only the common release declarations,
        # scored mask and preprocessing, training and calibration indices.
        if_contract._bind(package.context, package.result, pair, numeric)
    except Exception:
        raise ValueError('AE_BINDING_MISMATCH') from None
