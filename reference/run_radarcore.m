% Run this script after make reference has staged the clean vectors.
% All variables stay in the function. MATLAB run restores the caller's folder.
radarcore_main(fileparts(mfilename('fullpath')));

function radarcore_main(src)
    assert(strcmp(which('radar'), fullfile(src,'radar.m')), 'Unexpected radar function');
    out = fullfile(fileparts(src), 'evidence', 'reference');
    bank = fullfile(out,'vectors');
    manifestFile = fullfile(bank,'manifest.json');
    manifest = jsondecode(fileread(manifestFile));
    truthFile = fullfile(bank,'truth.json');
    assert(strcmp(digest(truthFile), manifest.truth_sha256), 'Wrong truth file');
    truth = jsondecode(fileread(truthFile));
    assert(manifest.schema == 1 && numel(manifest.frames) == 3 && numel(truth) == 3);
    receipt.schema = 1;
    receipt.version = version;
    receipt.release = version('-release');
    receipt.manifest_sha256 = digest(manifestFile);
    receipt.radar_sha256 = digest(fullfile(src,'radar.m'));
    receipt.entry_sha256 = digest(fullfile(src,'run_radarcore.m'));
    receipt.dimensions = [64 32];
    receipt.short_rejected = false;
    try
        radar(fullfile(out,'short.iq16'));
    catch err
        if ~strcmp(err.identifier, 'RadarCore:length')
            rethrow(err)
        end
        receipt.short_rejected = true;
    end
    assert(receipt.short_rejected, 'Truncated frame was accepted');
    dest = fullfile(out,'matlab');
    if ~isfolder(dest), mkdir(dest); end
    names = {'stationary','approaching','receding'};
    for i = 1:3
        frame = manifest.frames(i);
        name = names{i};
        assert(strcmp(frame.scenario,name) && strcmp(frame.file,[name '.iq16']));
        path = fullfile(bank, frame.file);
        row.scenario = name;
        row.input_sha256 = digest(path);
        assert(strcmp(row.input_sha256,frame.sha256) && frame.byte_count == 16384);
        rd = radar(path);
        assert(isequal(size(rd), receipt.dimensions) && all(isfinite(rd),'all'));
        [~,idx] = max(abs(rd(:)));
        [r,d] = ind2sub(size(rd),idx);
        row.range_bin = r - 1;
        row.doppler_bin = d - 17;
        assert(row.range_bin == truth(i).range_bin && row.doppler_bin == truth(i).doppler_bin);
        oracle = fullfile(out,'numpy',[name '.c128']);
        row.numpy_sha256 = digest(oracle);
        row.max_abs_error = max(abs(rd - read_complex(oracle)),[],'all');
        assert(isfinite(row.max_abs_error) && row.max_abs_error <= 1e-9, 'Complex map mismatch');
        result = fullfile(dest,[name '.c128']);
        write_complex(result,rd);
        row.matlab_sha256 = digest(result);
        receipt.frames(i) = row;
    end
    % A failed comparison never leaves a new success receipt.
    receipt.status = 'PASS';
    receipt.run_utc = char(datetime('now','TimeZone','UTC','Format','yyyy-MM-dd''T''HH:mm:ss''Z'''));
    write_text(fullfile(out,'matlab.json'),jsonencode(receipt,'PrettyPrint',true));
    fprintf('RadarCore MATLAB PASS, maximum complex error %.5g\n', max([receipt.frames.max_abs_error]));
end

function x = read_complex(path)
    fid = fopen(path,'rb','ieee-le');
    assert(fid >= 0);
    closeFile = onCleanup(@() fclose(fid));
    data = fread(fid,[2 inf],'double=>double');
    assert(isequal(size(data),[2 2048]));
    x = reshape(complex(data(1,:),data(2,:)),64,32);
end

function write_complex(path,x)
    fid = fopen(path,'wb','ieee-le');
    assert(fid >= 0);
    closeFile = onCleanup(@() fclose(fid));
    assert(fwrite(fid,[real(x(:)).';imag(x(:)).'],'double') == 4096);
end

function write_text(path,x)
    fid = fopen(path,'wt');
    assert(fid >= 0);
    closeFile = onCleanup(@() fclose(fid));
    fprintf(fid,'%s\n',x);
end

function result = digest(path)
    % MATLAB's standard JVM provides SHA-256. No signal or radar toolbox.
    fid = fopen(path,'rb');
    assert(fid >= 0);
    closeFile = onCleanup(@() fclose(fid));
    md = java.security.MessageDigest.getInstance('SHA-256');
    md.update(fread(fid,inf,'*int8'));
    bytes = typecast(md.digest(),'uint8');
    result = lower(reshape(dec2hex(bytes,2).',1,[]));
end
