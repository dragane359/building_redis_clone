class RadixNode:
    def __init__(self, prefix="", is_leaf=False):
        self.prefix = prefix
        self.children = {}
        self.is_leaf = is_leaf

class RadixTree:
    def __init__(self):
        self.root = RadixNode()
        self.latest_key = None
        self.min_ms = float('inf')
        self.max_ms = float('-inf')
        self.min_seq = float('inf')
        self.max_seq = float('-inf')

    def insert(self, word):
        curr = self.root
        self.latest_key = word
        self.min_ms = min(self.min_ms, int(word.split('-')[0]))
        self.max_ms = max(self.max_ms, int(word.split('-')[0]))
        self.min_seq = min(self.min_ms, int(word.split('-')[1]))
        self.max_seq = max(self.max_ms, int(word.split('-')[1]))

        i = 0
        while i < len(word):
            char = word[i]
            if char not in curr.children:
                # Case 1: No common prefix, create new child
                curr.children[char] = RadixNode(word[i:], True)
                return

            child = curr.children[char]
            edge = child.prefix
            
            # Find common prefix length
            common_len = 0
            while (common_len < len(edge) and 
                   i + common_len < len(word) and 
                   edge[common_len] == word[i + common_len]):
                common_len += 1
            
            if common_len < len(edge):
                # Case 2: Split the existing edge
                new_child = RadixNode(edge[:common_len], False)
                child.prefix = edge[common_len:]
                
                # Re-attach existing child to the new middle node
                new_child.children[child.prefix[0]] = child
                curr.children[char] = new_child
                
                # If there's remaining text in word, add it as a branch
                remaining_word = word[i + common_len:]
                if remaining_word:
                    new_child.children[remaining_word[0]] = RadixNode(remaining_word, True)
                else:
                    new_child.is_leaf = True
                return
            
            # Case 3: Fully matched the edge, move deeper
            curr = child
            i += common_len
        curr.is_leaf = True

    def search(self, word):
        curr = self.root
        i = 0
        while i < len(word):
            char = word[i]
            if char not in curr.children:
                return False
            
            child = curr.children[char]
            if not word.startswith(child.prefix, i):
                return False
            
            i += len(child.prefix)
            curr = child
            
        return curr.is_leaf
    
    def startswith(self, word):
        curr = self.root
        i = 0
        while i < len(word):
            char = word[i]
            if char not in curr.children:
                return False
            
            child = curr.children[char]

            if len(word) - i < len(child.prefix) and word != child.prefix[i:len(word)]:
                return False
            
            elif len(word) >= len(child.prefix) and not word.startswith(child.prefix, i):
                return False
            
            i += len(child.prefix)
            curr = child
            
        return True
    
    def get_all_words(self, node):
        suffixes = []
        for child in node.children:
            suffixes.extend(self.get_all_words(node.children[child]))
        curr_prefix = node.prefix 
        if '-' in node.prefix:
            curr_prefix = node.prefix.split('-')[1] 
        pref_and_suffix_combos = [curr_prefix + suffix for suffix in suffixes]
        if not suffixes:
            return [curr_prefix]
        return pref_and_suffix_combos

    def get_max_after_prefix(self, word):
        curr = self.root
        i = 0
        while i < len(word):
            char = word[i]
            child = curr.children[char]
            if len(word) - i < len(child.prefix) and word != child.prefix[i:len(word)]:
                curr = child
                break
            else:
                i += len(child.prefix)
            curr = child

        suffixes = self.get_all_words(curr)
        mx = 0
        for i in suffixes:
            mx = max(mx, int(i))
        return mx
    
    def find_all_keys_search_key_onwards(self, word):
        curr = self.root
        i = 0
        while i < len(word):
            char = word[i]
            child = curr.children[char]
            if len(word) - i < len(child.prefix) and word != child.prefix[i:len(word)]:
                curr = child
                break
            else:
                i += len(child.prefix)
            curr = child

        suffixes = self.get_all_words(curr)
        return suffixes
    
    def get_dicts_in_range(self, radix_tree_values_hm, ms, start, end):
        # if whole range, dont needa filter keys, but check if key exists before doing
        # else, do the key filtering
        if not self.startswith(ms):
            return []
        all_seq_nums = self.find_all_keys_search_key_onwards(ms + '-')
        if start:
            all_seq_nums = [seq for seq in all_seq_nums if int(seq) >= int(start)]
        if end:
            all_seq_nums = [seq for seq in all_seq_nums if int(seq) <= int(end)]
        all_seq_nums = sorted(list(all_seq_nums))
        res_arr = []
        for seq_num in all_seq_nums:
            new_elem_arr = []
            new_elem_arr.append(ms + '-' + seq_num)
            dict_to_add = radix_tree_values_hm[ms + '-' + seq_num]
            dict_flattened = []
            for k, v in dict_to_add.items():
                dict_flattened.append(k)
                dict_flattened.append(v)
            new_elem_arr += [dict_flattened,]
            res_arr += [new_elem_arr,]
        return res_arr

def add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection):
    if stream_name not in radix_tree_hm:
        radix_tree_hm[stream_name] = RadixTree()
    radix_tree = radix_tree_hm[stream_name]
    radix_tree.insert(stream_key)
    radix_tree_values_hm[stream_key] = dict_to_add


# find if time part exists in radix tree, if no, its 0, unless time part is 0
# if yes, go down the tree further and find the max value
# you need to search for "{key}-"
    


