import argparse
import copy
import sys
import xml.etree.ElementTree as ET

from datetime import datetime

from allowlist import ALLOWED_KEYS

class Main:
    ALLOWED_ATTRIBUTES = ["mcc", "mnc", "gid1", "gid2", "spn", "imsi", "device", "vendorSku", "hardwareSku", "board", "cid", "sku", "name"]
    UNWANTED_ATTRIBUTES = ["sdk"]

    def __init__(self):
        self.parser = argparse.ArgumentParser(description='Convert MTK carrier config to AOSP compatible one.')
        self.parser.add_argument('-i', '--input', nargs='+', help='input file path(s)', required=True)
        self.parser.add_argument('-o', '--output', help='output file path', required=True)

        self.args = self.parser.parse_args()

        self.input_files = self.args.input
        self.output_file = self.args.output

        self.roots = []
        self.output_roots = []

        for input_file in self.input_files:
            self.roots.append(ET.parse(input_file).getroot())

    def get_config_identity(self, config):
        """
        Returns a dictionary of attributes that define the 'identity' of the config.
        We exclude 'name' from identity because 'name' is just a label.
        Two configs are the same if their mcc, mnc, cid, etc. match.
        """
        identity_keys = ["mcc", "mnc", "gid1", "gid2", "spn", "imsi", "device", "vendorSku", "hardwareSku", "board", "cid", "sku", "name"]
        return {k: v for k, v in config.attrib.items() if k in identity_keys}

    def process_carrier_config(self, carrier_config):
        output_root = ET.Element('carrier_config_list')
        # We track identities (dictionaries) instead of just tuple(mcc,mnc)
        existing_identities = []

        for i, config in enumerate(carrier_config.findall('carrier_config')):
            # Skip carrier configs without attributes.
            if len(config.attrib) == 0 and i != 0:
                continue

            if any(attribute in config.attrib for attribute in self.UNWANTED_ATTRIBUTES):
                continue

            # Remove forbidden attributes.
            skip = False
            for attribute in list(config.attrib):
                if attribute not in self.ALLOWED_ATTRIBUTES:
                    # The old, original logic was to remove the unsupported attributes
                    # from the carrier config. However, depending on how the OEM configures
                    # these attributes, and the purposes they serve (such as disable VoLTE for
                    # a certain carrier in a certain firmware region, but not for another firmware region
                    # with the same carrier), removing them may cause the conflicts between the carrier configs to occur,
                    # therefore, the best way that we can handle this for now, is to just not include this carrier config.
                    #config.attrib.pop(attribute)
                    skip = True
            if skip:
                continue

            for child in config[:]:
                name = child.get('name')
                if name not in ALLOWED_KEYS:
                    config.remove(child)

            # If there are no children left as a result, skip this carrier config.
            if len(config) == 0:
                continue

            mcc = config.get('mcc')
            mnc = config.get('mnc')

            # Handle MNC splitting logic
            if mnc and ',' in mnc:
                mnc_list = mnc.split(',')
                for single_mnc in mnc_list:
                    # Create a temporary clone to check identity
                    temp_config = copy.deepcopy(config)
                    temp_config.attrib['mnc'] = single_mnc.strip()

                    identity = self.get_config_identity(temp_config)

                    if identity in existing_identities:
                        continue

                    output_root.append(temp_config)
                    existing_identities.append(identity)
            else:
                identity = self.get_config_identity(config)
                if identity in existing_identities:
                    continue

                output_root.append(copy.deepcopy(config))
                existing_identities.append(identity)

        return output_root

    # Sort configs by their filters, comparing numbers numerically
    def sort_key(self, config):
        key = []
        for attribute in self.ALLOWED_ATTRIBUTES:
            value = config.get(attribute, '')
            if value.isdigit():
                key.append((1, int(value), value))
            else:
                # Missing ('') sorts first, text sorts after numbers
                key.append((2 if value else 0, 0, value))
        return tuple(key)

    def run(self):
        for root in self.roots:
            new_root = self.process_carrier_config(root)
            self.output_roots.append(new_root)

        output_root = ET.Element('carrier_config_list')
        for root in self.output_roots:
            for config in root.findall('carrier_config'):

                # Determine the unique identity of this incoming config
                current_id = self.get_config_identity(config)

                existing_config = None

                # Search output_root for a config with the EXACT same identity
                for candidate in output_root.findall('carrier_config'):
                    candidate_id = self.get_config_identity(candidate)
                    if current_id == candidate_id:
                        existing_config = candidate
                        break
                if existing_config is not None:
                    # Merge the properties of the two carrier configs.
                    for child in config[:]:
                        name = child.get('name')
                        # If the property already exists, check if the value is the same.
                        existing_child = existing_config.find(f'*[@name="{name}"]')
                        if existing_child is not None:
                            existing_config.remove(existing_child)
                            existing_config.append(copy.deepcopy(child))
                        else:
                            # Add the property to the existing carrier config.
                            existing_config.append(copy.deepcopy(child))
                else:
                    # Add the carrier config to the list.
                    output_root.append(copy.deepcopy(config))

        # Sort the properties of each config by name
        for config in output_root:
            config[:] = sorted(config, key=lambda child: child.get('name', ''))

        output_root[:] = sorted(output_root, key=self.sort_key)

        # Strip stray whitespace and newlines around values
        for element in output_root.iter():
            if len(element) == 0 and element.text:
                element.text = element.text.strip()

        # Pretty print the XML.
        ET.indent(output_root, space="    ")

        # Write the XML to the output file.
        with open(self.output_file, 'wb') as f:
            f.write(b'<?xml version="1.0" encoding="utf-8"?>\n')
            ET.ElementTree(output_root).write(f, encoding='utf-8', xml_declaration=False)
            f.write(b'\n')

if __name__ == "__main__":
    main = Main()
    main.run()
