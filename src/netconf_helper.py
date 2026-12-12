
import os
import sys
import json
import paramiko
import xmltodict

from ncclient import manager


class CompatibleTransport(paramiko.Transport):
    """Translate RSA key identifiers into RSA-SHA2 preferences."""

    def __setattr__(self, name, value):
        if name == "_preferred_keys" and "ssh-rsa" in value:
            algorithms = []

            for algorithm in value:
                if algorithm == "ssh-rsa":
                    algorithms.extend([
                        "rsa-sha2-512",
                        "rsa-sha2-256",
                    ])
                else:
                    algorithms.append(algorithm)

            value = tuple(dict.fromkeys(algorithms))

        super().__setattr__(name, value)

    def start_client(self, *args, **kwargs):
        result = super().start_client(*args, **kwargs)

        if self.host_key_type not in (
            "rsa-sha2-512",
            "rsa-sha2-256",
        ):
            self.close()
            raise RuntimeError(
                "Unexpected host key algorithm"
            )

        return result


def main():
    original_transport = paramiko.Transport

    try:
        paramiko.Transport = CompatibleTransport

        with manager.connect(
            host=os.environ["CISCO_HOST"],
            port=830,
            username=os.environ["CISCO_USERNAME"],
            password=os.environ["CISCO_PASSWORD"],
            hostkey_verify=True,
            allow_agent=False,
            look_for_keys=False,
            device_params={"name": "iosxe"},
            timeout=15,
        ) as connection:

            response = connection.get_config(
                source="running",
                filter=("subtree", """
                    <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
                        <hostname/>
                    </native>
                """),
            )

            xml_data = response.xml
            session_id = connection.session_id

        parsed_data = xmltodict.parse(xml_data)

        hostname = parsed_data[
            "rpc-reply"
        ]["data"]["native"]["hostname"]

        if not isinstance(hostname, str) or not hostname.strip():
            raise ValueError("Device hostname missing")

        print(json.dumps({
            "status": "success",
            "session_id": session_id,
            "hostname": hostname,
            "rsa_sha2_verified": True,
            "raw_xml": xml_data,
        }))

        return 0

    except Exception as error:
        print(
            f"NETCONF_ERROR: {type(error).__name__}",
            file=sys.stderr,
        )
        return 1

    finally:
        paramiko.Transport = original_transport


if __name__ == "__main__":
    sys.exit(main())
