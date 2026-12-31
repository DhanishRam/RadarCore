function rd = radar(path)
%RADAR Read one raw IQ frame. Fast time runs down rows, slow time across columns.
    fid = fopen(path, 'rb', 'ieee-le');
    assert(fid >= 0, 'RadarCore:open', 'Cannot open raw input');
    closeFile = onCleanup(@() fclose(fid));
    fseek(fid, 0, 'eof');
    assert(ftell(fid) == 16384, 'RadarCore:length', 'Expected 4096 IQ pairs');
    frewind(fid);
    [pairs, count] = fread(fid, [2 4096], 'int16=>double');
    assert(count == 8192, 'RadarCore:length', 'Short read');
    x = reshape(complex(pairs(1,:), pairs(2,:)), 128, 32) / 32768;
    fast = 0.5 - 0.5*cos(2*pi*(0:127).'/128);
    slow = 0.5 - 0.5*cos(2*pi*(0:31)/32);
    r = fft(x .* fast, 128, 1) / 128;
    rd = fftshift(fft(r(1:64,:) .* slow, 32, 2) / 32, 2);
end
