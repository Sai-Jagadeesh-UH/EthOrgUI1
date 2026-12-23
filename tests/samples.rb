require 'csv'
require 'bigdecimal'
require 'date'

paths = Dir[File.join(__dir__, '../SampleFiles/*.csv')]
abort 'No sample CSV files found' if paths.empty?
paths.each do |path|
  rows = CSV.read(path, encoding: 'bom|utf-8', headers: true, skip_blanks: true)
  rows.each_with_index do |row, index|
    days = (Date.strptime(row['To'], '%m/%d/%Y') - Date.strptime(row['From'], '%m/%d/%Y')).to_i
    abort "#{path}: row #{index + 1}: duration mismatch" unless days == Integer(row['Days'])
    %w[Home Agency].each do |kind|
      amount = BigDecimal(row["#{kind} Rate"]) * days
      abort "#{path}: row #{index + 1}: #{kind} amount mismatch" unless amount == BigDecimal(row["#{kind} Amount"])
    end
  end
  puts "PASS: #{File.basename(path)}: #{rows.size} rows, dates and amounts match"
end
