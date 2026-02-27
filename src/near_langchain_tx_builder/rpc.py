from __future__ import annotations

import base64
import json
from typing import Any

import httpx

from .errors import NEARTxBuilderError

RPC_BY_NETWORK = {
    "mainnet": "https://rpc.mainnet.near.org",
    "testnet": "https://rpc.testnet.near.org",
}


class NEARRPCClient:
    def __init__(self, timeout_seconds: float = 15.0):
        self.timeout_seconds = timeout_seconds

    def _rpc(self, network: str, method: str, params: Any) -> dict[str, Any]:
        rpc_url = RPC_BY_NETWORK.get(network)
        if rpc_url is None:
            raise NEARTxBuilderError("invalid_network", "network must be mainnet or testnet", {"network": network})

        payload = {"jsonrpc": "2.0", "id": "near-langchain-tx-builder", "method": method, "params": params}
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(rpc_url, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise NEARTxBuilderError("rpc_error", "failed to reach NEAR RPC", {"reason": str(exc)}) from exc

        if "error" in data:
            err = data["error"]
            raise NEARTxBuilderError(
                "rpc_error",
                err.get("message", "NEAR RPC returned error"),
                {"rpc_error": err},
            )
        return data.get("result", {})

    def account_exists(self, account_id: str, network: str) -> bool:
        params = {"request_type": "view_account", "account_id": account_id, "finality": "final"}
        try:
            self._rpc(network, "query", params)
            return True
        except NEARTxBuilderError as exc:
            if exc.code == "rpc_error" and "does not exist" in exc.message.lower():
                return False
            raise

    def gas_price_yocto(self, network: str) -> str:
        result = self._rpc(network, "gas_price", [None])
        value = result.get("gas_price")
        if value is None:
            raise NEARTxBuilderError("rpc_error", "gas_price not found in RPC response")
        return str(value)

    def preflight_call_function(
        self,
        *,
        network: str,
        account_id: str,
        method_name: str,
        args: dict[str, Any],
    ) -> dict[str, Any]:
        args_json = json.dumps(args, separators=(",", ":")).encode("utf-8")
        params = {
            "request_type": "call_function",
            "account_id": account_id,
            "method_name": method_name,
            "args_base64": base64.b64encode(args_json).decode("ascii"),
            "finality": "final",
        }
        return self._rpc(network, "query", params)
