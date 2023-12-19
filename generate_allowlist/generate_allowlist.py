import argparse
import re

class Main:
    def __init__(self):
        self.parser = argparse.ArgumentParser(description='Generate a list of allowed CarrierConfig keys.')
        self.parser.add_argument('-i', '--input', help='input file path', required=True)
        self.parser.add_argument('-o', '--output', help='output file path', required=True)

        self.args = self.parser.parse_args()

        self.input_file = self.args.input
        self.output_file = self.args.output

    def main(self):
        with open(self.input_file, 'r', encoding='utf-8') as input_file:
            with open(self.output_file, 'w', encoding='utf-8') as output_file:
                output_file.write('ALLOWED_KEYS = [\n')
                for line in input_file:
                    match = re.match(r'^\s+public static final String KEY_(.*) =', line)
                    if match:
                        key = match.group(1).lower()
                        if key == 'prefix':
                            # bug?
                            continue

                        output_file.write(f"    '{key}',\n")
                output_file.write(']\n')

if __name__ == '__main__':
    Main().main()
