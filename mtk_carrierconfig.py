import argparse
import copy
import sys
import xml.etree.ElementTree as ET

from datetime import datetime

from allowlist import ALLOWED_KEYS

class Main:
    ALLOWED_ATTRIBUTES = ["mcc", "mnc", "cid", "imsi"]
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

    def process_carrier_config(self, carrier_config):
        output_root = ET.Element('carrier_config_list')
        existing_mcc_mncs = []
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

            if mnc:
                mnc_list = mnc.split(',')
                for single_mnc in mnc_list:
                    # Skip this mcc-mnc pair, as it already exists.
                    if (mcc, single_mnc) in existing_mcc_mncs:
                        continue

                    # Update the mnc attribute to be a single value.
                    config.attrib['mnc'] = single_mnc.strip()

                    output_root.append(copy.deepcopy(config))

                    # Add this mcc-mnc pair to the list.
                    existing_mcc_mncs.append((mcc, single_mnc))
            else:
                if (mcc, None) in existing_mcc_mncs:
                    # Skip this mcc-mnc pair, as it already exists.
                    continue

                output_root.append(copy.deepcopy(config))

                # Add this mcc-mnc pair to the list.
                existing_mcc_mncs.append((mcc, None))

        return output_root

    def run(self):
        for root in self.roots:
            new_root = self.process_carrier_config(root)
            self.output_roots.append(new_root)

        output_root = ET.Element('carrier_config_list')
        for root in self.output_roots:
            for config in root.findall('carrier_config'):
                mcc = config.get('mcc')
                mnc = config.get('mnc')
                if (mcc, mnc) == (None, None):
                    # Add the carrier config to the list.
                    output_root.append(copy.deepcopy(config))
                    continue

                # Find the carrier config with the same mcc-mnc pair.
                assert mcc is not None
                predicate = f'carrier_config[@mcc="{mcc}"]'
                if mnc is not None:
                    predicate += f'[@mnc="{mnc}"]'
                existing_config = output_root.find(predicate)
                if existing_config is not None:
                    # Merge the properties of the two carrier configs.
                    for child in config[:]:
                        name = child.get('name')
                        value = child.get('value')

                        # If the property already exists, check if the value is the same.
                        existing_child = existing_config.find(f'*[@name="{name}"]')
                        if existing_child is not None:
                            if existing_child.get('value') != value:
                                print(f'Property {name} has conflicting values: {existing_child.get("value")} and {value}')
                                print(f'Carrier config 1:\n     {ET.tostring(existing_config, encoding="unicode")}')
                                print(f'Carrier config 2:\n     {ET.tostring(config, encoding="unicode")}')
                                print(predicate)
                                print('Please resolve the conflict and try again.')
                                sys.exit(1)
                        else:
                            # Add the property to the existing carrier config.
                            existing_config.append(copy.deepcopy(child))
                else:
                    # Add the carrier config to the list.
                    output_root.append(copy.deepcopy(config))

        # sort by mcc
        output_root[:] = sorted(output_root, key=lambda child: child.get('mcc', '0'))

        # Pretty print the XML.
        ET.indent(output_root, space="    ")

        # Write the XML to the output file.
        ET.ElementTree(output_root).write(self.output_file, encoding='utf-8', xml_declaration=True)

main = Main()
main.run()
