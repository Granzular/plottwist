% Independent GNU Octave reference for Benchmark 4 deterministic DSP paths.
% The input x is supplied by the Python test harness. This isolates the
% algorithm/shape comparison from the MATLAB-vs-NumPy randn sequence.
fs = 2000;
T = 2;
filter_order = 5;
fc = 120;
f_signal = 50;
f_noise1 = 300;
f_noise2 = 650;
Omega_c = 2*fs*tan(pi*fc/fs);

[ba, aa] = butter(filter_order, Omega_c, 's');
% Octave's bilinear API accepts the sample period T; MATLAB accepts fs.
[bz, az] = bilinear(ba, aa, 1/fs);
[b_ref, a_ref] = butter(filter_order, fc/(fs/2), 'low');
coefficient_error_b = max(abs(bz - b_ref));
coefficient_error_a = max(abs(az - a_ref));

[z, p, k] = tf2zp(bz, az);
pole_magnitudes = abs(p);
is_stable = all(pole_magnitudes < 1);
peak_pole = max(pole_magnitudes);

y = filter(bz, az, x);
[H, f] = freqz(bz, az, 2048, fs);
magnitude_db = 20*log10(abs(H) + eps);
phase_response = unwrap(angle(H));

[impulse_response, impulse_samples] = impz(bz, az, 64);

N = length(x);
nfft = 2^nextpow2(N);
X = fft(x, nfft);
Y = fft(y, nfft);
P2_x = abs(X/N);
P2_y = abs(Y/N);
P1_x = P2_x(1:nfft/2+1);
P1_y = P2_y(1:nfft/2+1);
P1_x(2:end-1) = 2*P1_x(2:end-1);
P1_y(2:end-1) = 2*P1_y(2:end-1);
f_fft = fs*(0:nfft/2)/nfft;
