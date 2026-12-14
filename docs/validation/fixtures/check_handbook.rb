# Independent reader for only the synthetic AsciiDoc fixtures.
require 'asciidoctor'

def read(body)
  doc = Asciidoctor.load(body, safe: :secure, sourcemap: true, header_footer: false)
  visible = doc.convert.gsub(/<[^<>]+>/, '').lines.map(&:strip).reject(&:empty?)
  rows = doc.find_by.map { |node| [node.context, node.lineno] }
  raise 'Unexpected text' unless visible[5..6] == ['Support P1 sous 15 minutes.', 'Référence INC-0427']
  raise 'Wrong delay' unless visible[12..13] == ['Opale', '12 heures']
  raise 'Private data' if visible.join.include?('MASKED')
  raise 'Wrong line' unless rows.include?([:paragraph, 14]) && rows.count([:table_cell, 30]) == 2
  visible
end

raise 'Unexpected reader' unless Asciidoctor::VERSION == '2.0.26'
body = File.read('tests/data/support.adoc', encoding: 'UTF-8')
raise 'Fixture mismatch' unless body == File.read('tests/data/support.asciidoc', encoding: 'UTF-8')
sample = read(body)
clock = Process::CLOCK_MONOTONIC
start = Process.clock_gettime(Process::CLOCK_PROCESS_CPUTIME_ID)
times = Array.new(250) do
  before = Process.clock_gettime(clock)
  raise 'Unstable reading' unless read(body) == sample
  (Process.clock_gettime(clock) - before) * 1_000_000
end.sort
cpu = Process.clock_gettime(Process::CLOCK_PROCESS_CPUTIME_ID) - start
puts ['Asciidoctor', sample.length, ((times[124] + times[125]) / 2).round(2),
      times[237].round(2), (cpu * 1000).round(2)].join(' ')
