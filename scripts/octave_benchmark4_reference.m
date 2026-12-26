% Independent GNU Octave reference for Benchmark 4 deterministic DSP paths.
% The random input is intentionally excluded: MATLAB's seeded Ziggurat stream
% is not reproduced by NumPy RandomState and must be validated separately.
fs = 2000;
filter_order = 5;
fc = 120;
Omega_c = 2*fs*tan(pi*fc/fs);

[ba, aa] = butter(filter_order, Omega_c, 's');
[bz, az] = bilinear(ba, aa, fs);
[b_ref, a_ref] = butter(filter_order, fc/(fs/2), 'low');

[z, p, k] = tf2zp(bz, az);
[H, f] = freqz(bz, az, 2048, fs);
[impulse_response, impulse_samples] = impz(bz, az, 64);
