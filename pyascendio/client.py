from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import logging

import requests

from urllib.parse import quote, urlparse


class AscendioClient:
    def __init__(
        self,
        hostname,
        access_key,
        secret_key,
        default_timeout=30,
        logger: logging.Logger | None = None,
        session: requests.Session | None = None,
    ):
        self.log = logger or logging.getLogger(__name__)
        self.hostname = hostname
        self.access_key = access_key
        self.secret_key = secret_key
        self.base_url = f"https://{hostname}"
        self.default_timeout = default_timeout
        self.session = session or requests.Session()
        self._exchange_tokens()

    def _aws_v4_headers(self, method, url, hostname, access_key, secret_key):
        now = datetime.utcnow()
        amz_timestamp = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")

        parsed = urlparse(url)
        canonical_path = quote(parsed.path or "/", safe="/-_.~")
        canonical_headers = f"host:{hostname}\n" + f"x-amz-date:{amz_timestamp}\n"
        signed_headers = "host;x-amz-date"

        payload_hash = hashlib.sha256(b"").hexdigest()
        canonical_request = f"{method}\n{canonical_path}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"

        scope = f"{date_stamp}//ascend/aws4_request"
        string_to_sign = f"AWS4-HMAC-SHA256\n{amz_timestamp}\n{scope}\n{hashlib.sha256(canonical_request.encode()).hexdigest()}"

        k_date = hmac.new(
            ("AWS4" + secret_key).encode(), date_stamp.encode(), hashlib.sha256
        ).digest()
        k_region = hmac.new(k_date, b"", hashlib.sha256).digest()
        k_service = hmac.new(k_region, b"ascend", hashlib.sha256).digest()
        k_signing = hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()
        signature = hmac.new(
            k_signing, string_to_sign.encode(), hashlib.sha256
        ).hexdigest()

        authz = f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed_headers}, Signature={signature}"
        return {"Authorization": authz, "X-Amz-Date": amz_timestamp}

    def _exchange_tokens(self):
        # token_url = f"{self.base_url}:443/authn/tokenExchange" just in case we need to specify the port, we really should not need it, let's check
        token_url = f"{self.base_url}/authn/tokenExchange"
        self.log.info("Requesting Ascend token exchange at %s", token_url)
        headers = self._aws_v4_headers(
            method="POST",
            url=token_url,
            hostname=self.hostname,
            access_key=self.access_key,
            secret_key=self.secret_key,
        )
        r = self.session.post(
            url=token_url, headers=headers, timeout=self.default_timeout
        )
        r.raise_for_status()
        data = r.json()["data"]
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]
        self.expiry = datetime.now(UTC) + timedelta(minutes=30)
        self.log.info(
            "Ascend tokens received; expiry set to %s", self.expiry.isoformat()
        )

    def _refresh_tokens_if_needed(self):
        if datetime.now(UTC) >= self.expiry:
            self.log.info(
                "Ascend token expired at %s; requesting refresh",
                datetime.now(UTC).isoformat(),
            )
            self._exchange_tokens()

    def _headers(self):
        self._refresh_tokens_if_needed()
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        }

    def get(self, path, **kwargs):
        url = f"{self.base_url}{path}"
        self.log.info("Sending GET request to %s", url)
        r = self.session.get(
            url, headers=self._headers(), timeout=self.default_timeout, **kwargs
        )
        r.raise_for_status()
        return r

    def post(self, path, data=None, json=None, **kwargs):
        url = f"{self.base_url}{path}"
        self.log.info("Sending POST request to %s", url)
        r = self.session.post(
            url,
            headers=self._headers(),
            data=data,
            json=json,
            timeout=self.default_timeout,
            **kwargs,
        )
        r.raise_for_status()
        return r

    def patch(self, path, data=None, json=None, **kwargs):
        url = f"{self.base_url}{path}"
        self.log.info("Sending PATCH request to %s", url)
        r = self.session.patch(
            url,
            headers=self._headers(),
            data=data,
            json=json,
            timeout=self.default_timeout,
            **kwargs,
        )
        r.raise_for_status()
        return r

    def delete(self, path, **kwargs):
        url = f"{self.base_url}{path}"
        self.log.info("Sending DELETE request to %s", url)
        r = self.session.delete(
            url,
            headers=self._headers(),
            timeout=self.default_timeout,
            **kwargs,
        )
        r.raise_for_status()
        return r

    def close(self):
        self.session.close()

    def create_component_group(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/groups"
        return self.post(path, json=json, data=data, **kwargs)

    def create_connection(self, data_service_id, json=None, data=None, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/connections"
        return self.post(path, json=json, data=data, **kwargs)

    def create_container_image(self, json=None, data=None, **kwargs):
        path = f"/api/v1/envs/container_images"
        return self.post(path, json=json, data=data, **kwargs)

    def create_data_feed(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs"
        return self.post(path, json=json, data=data, **kwargs)

    def create_data_feed_connector(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs"
        return self.post(path, json=json, data=data, **kwargs)

    def create_dataflow(self, data_service_id, json=None, data=None, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects"
        return self.post(path, json=json, data=data, **kwargs)

    def create_data_service(self, json=None, data=None, **kwargs):
        path = f"/api/v1/organizations"
        return self.post(path, json=json, data=data, **kwargs)

    def create_data_service_credentials(
        self, data_service_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/vault"
        return self.post(path, json=json, data=data, **kwargs)

    def create_data_share(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares"
        return self.post(path, json=json, data=data, **kwargs)

    def create_data_share_connector(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors"
        return self.post(path, json=json, data=data, **kwargs)

    def create_read_connector(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources"
        return self.post(path, json=json, data=data, **kwargs)

    def create_site_connection(self, json=None, data=None, **kwargs):
        path = f"/api/v1/connections"
        return self.post(path, json=json, data=data, **kwargs)

    def create_site_credentials(self, json=None, data=None, **kwargs):
        path = f"/api/v1/credentials/vault"
        return self.post(path, json=json, data=data, **kwargs)

    def create_spark_cluster_pool(self, json=None, data=None, **kwargs):
        path = f"/api/v1/envs/spark_cluster_pools"
        return self.post(path, json=json, data=data, **kwargs)

    def create_transform(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views"
        return self.post(path, json=json, data=data, **kwargs)

    def create_write_connector(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks"
        return self.post(path, json=json, data=data, **kwargs)

    def delete_component_group(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/groups/{id}"
        return self.delete(path, **kwargs)

    def delete_connection(self, data_service_id, connection_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/connections/{connection_id}"
        return self.delete(path, **kwargs)

    def delete_container_image(self, label, **kwargs):
        path = f"/api/v1/envs/container_images/{label}"
        return self.delete(path, **kwargs)

    def delete_data_feed(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}"
        )
        return self.delete(path, **kwargs)

    def delete_data_feed_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}"
        )
        return self.delete(path, **kwargs)

    def delete_dataflow(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}"
        return self.delete(path, **kwargs)

    def delete_data_service(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}"
        return self.delete(path, **kwargs)

    def delete_data_service_credentials(self, data_service_id, credential_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/vault/{credential_id}"
        return self.delete(path, **kwargs)

    def delete_data_share(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}"
        return self.delete(path, **kwargs)

    def delete_data_share_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}"
        return self.delete(path, **kwargs)

    def delete_read_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}"
        return self.delete(path, **kwargs)

    def delete_site_connection(self, connection_id, **kwargs):
        path = f"/api/v1/connections/{connection_id}"
        return self.delete(path, **kwargs)

    def delete_site_credentials(self, credential_id, **kwargs):
        path = f"/api/v1/credentials/vault/{credential_id}"
        return self.delete(path, **kwargs)

    def delete_spark_cluster_pool(self, uuid, **kwargs):
        path = f"/api/v1/envs/spark_cluster_pools/{uuid}"
        return self.delete(path, **kwargs)

    def delete_transform(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}"
        )
        return self.delete(path, **kwargs)

    def delete_write_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}"
        )
        return self.delete(path, **kwargs)

    def download_logs(self, **kwargs):
        path = f"/api/v1/logs/download"
        return self.get(path, **kwargs)

    def get_ascend_version(self, **kwargs):
        path = f"/api/v1/version"
        return self.get(path, **kwargs)

    def get_component_group(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/groups/{id}"
        return self.get(path, **kwargs)

    def get_connection(self, data_service_id, connection_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/connections/{connection_id}"
        return self.get(path, **kwargs)

    def get_connection_type(self, data_service_id, connection_type_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/connection_types/{connection_type_id}"
        return self.get(path, **kwargs)

    def get_container_image(self, label, **kwargs):
        path = f"/api/v1/envs/container_images/{label}"
        return self.get(path, **kwargs)

    def get_data_feed(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}"
        )
        return self.get(path, **kwargs)

    def get_data_feed_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}"
        )
        return self.get(path, **kwargs)

    def get_data_feed_connector_partitions(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}/partitions"
        return self.get(path, **kwargs)

    def get_data_feed_connector_records(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}/records"
        return self.get(path, **kwargs)

    def get_data_feed_connector_schema(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}/schema"
        return self.get(path, **kwargs)

    def get_data_feed_connector_state(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}/state"
        return self.get(path, **kwargs)

    def get_data_feed_connector_statistics(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}/statistics"
        return self.get(path, **kwargs)

    def get_data_feed_for_data_feed_connector(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{id}/pub"
        return self.get(path, **kwargs)

    def get_data_feed_partitions(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}/partitions"
        return self.get(path, **kwargs)

    def get_data_feed_records(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}/records"
        return self.get(path, **kwargs)

    def get_data_feed_schema(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}/schema"
        return self.get(path, **kwargs)

    def get_data_feed_state(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}/state"
        return self.get(path, **kwargs)

    def get_data_feed_statistics(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}/statistics"
        return self.get(path, **kwargs)

    def get_data_feed_subscribers(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{id}/subs"
        return self.get(path, **kwargs)

    def get_dataflow(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}"
        return self.get(path, **kwargs)

    def get_dataflow_data_plane_config(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/dataplane_configuration"
        return self.get(path, **kwargs)

    def get_data_service(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}"
        return self.get(path, **kwargs)

    def get_data_service_data_plane_config(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/dataplane_configuration"
        return self.get(path, **kwargs)

    def get_data_service_runtime_environment(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/runtime_environment"
        return self.get(path, **kwargs)

    def get_data_share(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}"
        return self.get(path, **kwargs)

    def get_data_share_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}"
        return self.get(path, **kwargs)

    def get_data_share_connector_partitions(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/partitions"
        return self.get(path, **kwargs)

    def get_data_share_connector_records(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/records"
        return self.get(path, **kwargs)

    def get_data_share_connector_schema(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/schema"
        return self.get(path, **kwargs)

    def get_data_share_connectors_for_data_share(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}/share-connectors"
        return self.get(path, **kwargs)

    def get_data_share_connector_state(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/state"
        return self.get(path, **kwargs)

    def get_data_share_connector_statistics(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/statistics"
        return self.get(path, **kwargs)

    def get_data_share_for_data_share_connector(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/share"
        return self.get(path, **kwargs)

    def get_data_share_partitions(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}/partitions"
        return self.get(path, **kwargs)

    def get_data_share_records(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}/records"
        return self.get(path, **kwargs)

    def get_data_share_schema(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}/schema"
        return self.get(path, **kwargs)

    def get_data_share_state(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}/state"
        return self.get(path, **kwargs)

    def get_data_share_statistics(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{id}/statistics"
        return self.get(path, **kwargs)

    def get_env_config(self, config_key, **kwargs):
        path = f"/api/v1/envs/env_config/{config_key}"
        return self.get(path, **kwargs)

    def get_logs(self, **kwargs):
        path = f"/api/v1/logs"
        return self.get(path, **kwargs)

    def get_read_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}"
        return self.get(path, **kwargs)

    def get_read_connector_errors(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/errors"
        return self.get(path, **kwargs)

    def get_read_connector_partitions(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/partitions"
        return self.get(path, **kwargs)

    def get_read_connector_quality_test_results(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/quality-test-results"
        return self.get(path, **kwargs)

    def get_read_connector_records(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/records"
        return self.get(path, **kwargs)

    def get_read_connector_schema(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/schema"
        return self.get(path, **kwargs)

    def get_read_connector_state(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/state"
        return self.get(path, **kwargs)

    def get_read_connector_statistics(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/statistics"
        return self.get(path, **kwargs)

    def get_read_connector_warnings(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/warnings"
        return self.get(path, **kwargs)

    def get_site_connection(self, connection_id, **kwargs):
        path = f"/api/v1/connections/{connection_id}"
        return self.get(path, **kwargs)

    def get_spark_cluster_pool(self, uuid, **kwargs):
        path = f"/api/v1/envs/spark_cluster_pools/{uuid}"
        return self.get(path, **kwargs)

    def get_spark_cluster_pool_status(self, uuid, **kwargs):
        path = f"/api/v1/envs/spark_cluster_pool_status/{uuid}"
        return self.get(path, **kwargs)

    def get_transform(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}"
        )
        return self.get(path, **kwargs)

    def get_transform_errors(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/errors"
        return self.get(path, **kwargs)

    def get_transform_partitions(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/partitions"
        return self.get(path, **kwargs)

    def get_transform_quality_test_results(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/quality-test-results"
        return self.get(path, **kwargs)

    def get_transform_records(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/records"
        return self.get(path, **kwargs)

    def get_transform_schema(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/schema"
        return self.get(path, **kwargs)

    def get_transform_state(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/state"
        return self.get(path, **kwargs)

    def get_transform_statistics(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/statistics"
        return self.get(path, **kwargs)

    def get_transform_warnings(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/warnings"
        return self.get(path, **kwargs)

    def get_write_connector(self, data_service_id, dataflow_id, id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}"
        )
        return self.get(path, **kwargs)

    def get_write_connector_errors(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/errors"
        return self.get(path, **kwargs)

    def get_write_connector_partitions(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/partitions"
        return self.get(path, **kwargs)

    def get_write_connector_state(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/state"
        return self.get(path, **kwargs)

    def get_write_connector_statistics(
        self, data_service_id, dataflow_id, id, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/statistics"
        return self.get(path, **kwargs)

    def get_write_connector_warnings(self, data_service_id, dataflow_id, id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/warnings"
        return self.get(path, **kwargs)

    def list_component_groups(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/groups"
        return self.get(path, **kwargs)

    def list_connections(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/connections"
        return self.get(path, **kwargs)

    def list_connection_types(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/connection_types"
        return self.get(path, **kwargs)

    def list_container_images(self, **kwargs):
        path = f"/api/v1/envs/container_images"
        return self.get(path, **kwargs)

    def list_data_feed_connectors(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs"
        return self.get(path, **kwargs)

    def list_data_feeds(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs"
        return self.get(path, **kwargs)

    def list_dataflow_components(self, data_service_id, dataflow_id, **kwargs):
        path = (
            f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/components"
        )
        return self.get(path, **kwargs)

    def list_dataflows(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects"
        return self.get(path, **kwargs)

    def list_data_service_components(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/components"
        return self.get(path, **kwargs)

    def list_data_service_credentials(self, data_service_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/vault"
        return self.get(path, **kwargs)

    def list_data_service_roles(self, **kwargs):
        path = f"/authz/v1/org_roles"
        return self.get(path, **kwargs)

    def list_data_services(self, **kwargs):
        path = f"/api/v1/organizations"
        return self.get(path, **kwargs)

    def list_data_share_connectors(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors"
        return self.get(path, **kwargs)

    def list_data_shares(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares"
        return self.get(path, **kwargs)

    def list_read_connectors(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources"
        return self.get(path, **kwargs)

    def list_site_connections(self, **kwargs):
        path = f"/api/v1/connections"
        return self.get(path, **kwargs)

    def list_site_credentials(self, **kwargs):
        path = f"/api/v1/credentials/vault"
        return self.get(path, **kwargs)

    def list_spark_cluster_pools(self, **kwargs):
        path = f"/api/v1/envs/spark_cluster_pools"
        return self.get(path, **kwargs)

    def list_transforms(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views"
        return self.get(path, **kwargs)

    def list_write_connectors(self, data_service_id, dataflow_id, **kwargs):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks"
        return self.get(path, **kwargs)

    def preview_connection(
        self, data_service_id, connection_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/connections/{connection_id}/preview"
        return self.post(path, json=json, data=data, **kwargs)

    def refresh_read_connector(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/refresh"
        return self.post(path, json=json, data=data, **kwargs)

    def refresh_scheduled_data_share_connector(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/refresh"
        return self.post(path, json=json, data=data, **kwargs)

    def reset_dataflow_errors(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/reset-errors"
        return self.post(path, json=json, data=data, **kwargs)

    def reset_read_connector_errors(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/reset-errors"
        return self.post(path, json=json, data=data, **kwargs)

    def reset_transform_errors(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/reset-errors"
        return self.post(path, json=json, data=data, **kwargs)

    def reset_write_connector_errors(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/reset-errors"
        return self.post(path, json=json, data=data, **kwargs)

    def share_connection(
        self,
        data_service_id,
        connection_id,
        target_data_service_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/connections/{connection_id}/share_to/{target_data_service_id}"
        return self.post(path, json=json, data=data, **kwargs)

    def update_component_group(
        self,
        data_service_id,
        dataflow_id,
        component_group_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/groups/{component_group_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_connection(
        self, data_service_id, connection_id_value, json=None, data=None, **kwargs
    ):
        path = (
            f"/api/v1/organizations/{data_service_id}/connections/{connection_id_value}"
        )
        return self.patch(path, json=json, data=data, **kwargs)

    def update_container_image(self, label, json=None, data=None, **kwargs):
        path = f"/api/v1/envs/container_images/{label}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_feed(
        self, data_service_id, dataflow_id, data_feed_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/pubs/{data_feed_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_feed_connector(
        self,
        data_service_id,
        dataflow_id,
        data_feed_connector_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/subs/{data_feed_connector_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_dataflow(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_dataflow_data_plane_config(
        self, data_service_id, dataflow_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/dataplane_configuration"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_service(self, id, json=None, data=None, **kwargs):
        path = f"/api/v1/organizations/{id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_service_credentials(
        self, data_service_id, credential_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/vault/{credential_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_service_data_plane_config(
        self, data_service_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/dataplane_configuration"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_service_runtime_environment(
        self, data_service_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/runtime_environment"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_share(
        self,
        data_service_id,
        dataflow_id,
        data_share_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/shares/{data_share_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_share_connector(
        self,
        data_service_id,
        dataflow_id,
        data_share_connector_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{data_share_connector_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_data_share_connector_paused_state(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/share-connectors/{id}/paused-state"
        return self.post(path, json=json, data=data, **kwargs)

    def update_read_connector(
        self,
        data_service_id,
        dataflow_id,
        read_connector_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{read_connector_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_read_connector_paused_state(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sources/{id}/paused-state"
        return self.post(path, json=json, data=data, **kwargs)

    def update_site_connection(self, id_value, json=None, data=None, **kwargs):
        path = f"/api/v1/connections/{id_value}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_site_credentials(self, credential_id, json=None, data=None, **kwargs):
        path = f"/api/v1/credentials/vault/{credential_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_spark_cluster_pool(self, uuid, json=None, data=None, **kwargs):
        path = f"/api/v1/envs/spark_cluster_pools/{uuid}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_transform(
        self, data_service_id, dataflow_id, transform_id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{transform_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_transform_paused_state(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/views/{id}/paused-state"
        return self.post(path, json=json, data=data, **kwargs)

    def update_write_connector(
        self,
        data_service_id,
        dataflow_id,
        write_connector_id,
        json=None,
        data=None,
        **kwargs,
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{write_connector_id}"
        return self.patch(path, json=json, data=data, **kwargs)

    def update_write_connector_paused_state(
        self, data_service_id, dataflow_id, id, json=None, data=None, **kwargs
    ):
        path = f"/api/v1/organizations/{data_service_id}/projects/{dataflow_id}/sinks/{id}/paused-state"
        return self.post(path, json=json, data=data, **kwargs)
