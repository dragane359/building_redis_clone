class RadixNode:
    def __init__(self, prefix="", is_leaf=False):
        self.prefix = prefix
        self.children = {}
        self.is_leaf = is_leaf

class RadixTree:
    def __init__(self):
        self.root = RadixNode()
        self.latest_key = None

    def insert(self, word):
        curr = self.root
        self.latest_key = word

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
        print(word)
        curr = self.root
        i = 0
        while i < len(word):
            char = word[i]
            if char not in curr.children:
                return False
            
            child = curr.children[char]
            print(word, child.prefix, i)

            if len(word) < len(child.prefix) and word != child.prefix[:len(word)]:
                return False
            
            elif len(word) >= len(child.prefix) and not word.startswith(child.prefix, i):
                return False
            
            i += len(child.prefix)
            curr = child
            
        return True
    
    def get_mx_word(self, mx, node):
        for char, child_node in node.children:
            mx = max(mx, child_node.prefix + self.get_mx_word(child_node))
        return mx

    def get_max_after_prefix(self, word):
        curr = self.root
        i = 0
        while i < len(word):
            char = word[i]
            child = curr.children[char]
            if len(word) < len(child.prefix):
                i += len(word)
            else:
                i += len(child.prefix)
            curr = child
        print(child.prefix)
        mx = ''
        if '-' in child.prefix:
            mx = child.prefix.split('-')[1] 
        return self.get_mx_word(mx, curr)



def add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection):
    if stream_name not in radix_tree_hm:
        radix_tree_hm[stream_name] = RadixTree()
    radix_tree = radix_tree_hm[stream_name]
    radix_tree.insert(stream_key)
    radix_tree_values_hm[stream_key] = dict_to_add


# find if time part exists in radix tree, if no, its 0, unless time part is 0
# if yes, go down the tree further and find the max value
# you need to search for "{key}-"
    


